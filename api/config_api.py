import asyncio
import orjson
import aiofiles
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel
from core.config import settings
from core.key_utils import is_placeholder_key, resolve_provider_keys
from core.provider_catalog import CODEX_BASE_URL, CLAUDE_BASE_URL, is_local_provider, with_builtin_providers
from services.codex_client import create_ai_client
import window_manager
from services.llm_service import verify_provider_connection
from services.vision_service import verify_vision_provider_connection
from core.env_utils import env_manager
import shutil
import os

router = APIRouter()

class TransparencyRequest(BaseModel):
    transparency: float  # 0.0 to 1.0

class TransparencyPercentRequest(BaseModel):
    percent: int  # 0 to 100

class ProviderVerifyRequest(BaseModel):
    name: str
    model: str

class SaveProvidersRequest(BaseModel):
    providers: list

class SaveKeyRequest(BaseModel):
    key: str

@router.get("/api/config")
async def get_config():
    """
    Returns frontend configuration values including DEV_MODE.
    This allows JavaScript to access centralized config values.
    """
    return {
        "DEV_MODE": settings.DEV_MODE,
        "LOG_LEVEL": settings.LOG_LEVEL,
        "VOICE_TRANSCRIPTION_AVAILABLE": not is_placeholder_key(settings.DEEPGRAM_API_KEY),
        "CAPTURE_PROTECTION_ENABLED": not settings.DEV_MODE and window_manager.window_manager.is_windows,
        "DESKTOP_OVERLAY": window_manager.window_manager.is_macos and window_manager.window_manager.window is not None,
        "NATIVE_SCREENSHOT": window_manager.window_manager.is_macos
    }

@router.get("/api/overlay/startup")
async def overlay_startup():
    from core.overlay_config import load_overlay_config
    try:
        return load_overlay_config()
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=503, detail=f"Fix overlay_config.json and restart Aura: {error}")


class OverlayRequest(BaseModel):
    enabled: bool


@router.get("/api/overlay")
async def overlay_status():
    manager = window_manager.window_manager
    listener = manager.hotkey_listener
    backend = getattr(listener, 'backend', None)
    failures = list(getattr(getattr(listener, 'registered', None), 'failures', []) or []) if backend == 'registered-hotkeys' else []
    recording = None
    capture_backend = None
    native_window = None
    if manager.is_macos and manager.mac_controls:
        try:
            from Quartz import CGPreflightScreenCaptureAccess
            recording = bool(CGPreflightScreenCaptureAccess())
        except ImportError:
            pass
        from core.macos_screenshot import CAPTURE_BACKEND
        capture_backend = CAPTURE_BACKEND
        native_window = await asyncio.to_thread(manager.mac_controls.get_state)
    return {"enabled": manager.overlay_enabled, "keyboard_ready": manager.global_hotkeys_active,
            "available": manager.is_macos and manager.window is not None, "process_id": os.getpid(),
            "keyboard_backend": backend, "unavailable_shortcuts": failures,
            "screen_recording_ready": recording, "capture_backend": capture_backend, "native_window": native_window}


@router.post("/api/overlay")
async def configure_overlay(request: OverlayRequest):
    try:
        await asyncio.to_thread(window_manager.window_manager.set_overlay_mode, request.enabled)
    except PermissionError as error:
        raise HTTPException(status_code=403, detail=str(error))
    except (RuntimeError, TimeoutError) as error:
        raise HTTPException(status_code=409, detail=str(error))
    return await overlay_status()


@router.post("/api/overlay/hide")
async def hide_overlay():
    manager = window_manager.window_manager
    if not manager.overlay_enabled:
        raise HTTPException(status_code=409, detail="No desktop overlay is running.")
    await asyncio.to_thread(manager.toggle_visibility)
    return {"success": True}


@router.post("/api/overlay/summon")
async def summon_overlay():
    success = await asyncio.to_thread(window_manager.window_manager.summon_overlay)
    if not success:
        raise HTTPException(status_code=409, detail="Start a desktop overlay session first.")
    return {"success": True}


@router.post("/api/overlay/reveal")
async def reveal_overlay():
    manager = window_manager.window_manager
    if not await asyncio.to_thread(manager.reveal_overlay):
        raise HTTPException(status_code=409, detail="No desktop overlay is running.")
    return {"success": True, "native_window": await asyncio.to_thread(manager.mac_controls.get_state)}


@router.post("/api/screenshot")
async def capture_native_screenshot():
    """macOS only: the web view can capture only its own window, so capture natively."""
    if not window_manager.window_manager.is_macos:
        raise HTTPException(status_code=404, detail="Native screenshots are only used on macOS.")
    try:
        image = await asyncio.to_thread(window_manager.window_manager.capture_screen)
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Screenshot failed: {e}")
    return Response(content=image, media_type="image/jpeg")

@router.get("/api/codex/status")
async def get_codex_status():
    return await get_local_provider_status(CODEX_BASE_URL)


@router.get("/api/claude/status")
async def get_claude_status():
    return await get_local_provider_status(CLAUDE_BASE_URL)


async def get_local_provider_status(base_url):
    """Check local assistant authentication without generating an answer."""
    try:
        status = await create_ai_client(base_url, '').status()
        return {"success": True, "connected": True, "auth_mode": status["auth_mode"]}
    except Exception as error:
        return {"success": False, "connected": False, "error": str(error)}


@router.get("/api/ai-providers")
async def get_ai_providers():
    """
    Reads the ai_providers.json file and returns a list of providers
    to the frontend, excluding sensitive API keys.
    """
    try:
        if not os.path.exists("ai_providers.json"):
            if os.path.exists("ai_providers.example.json"):
                print("📝 ai_providers.json not found, creating from example...")
                shutil.copy("ai_providers.example.json", "ai_providers.json")
            else:
                raise HTTPException(status_code=404, detail="ai_providers.json and example not found")

        async with aiofiles.open("ai_providers.json", "rb") as f:
            file_content = await f.read()
            providers = with_builtin_providers(orjson.loads(file_content))
        
        # Sanitize the data before sending to the client
        client_safe_providers = [
            {
                "name": p.get("name"),
                "configured": is_local_provider(p.get("baseURL")) or bool(resolve_provider_keys(p)),
                "models": p.get("models", []),
                "visionModels": p.get("visionModels", []),
                "supportsVision": p.get("supportsVision", False),
                # Images this provider accepts in a single request. The
                # screenshot queue caps itself to this so a batch is never
                # assembled that the selected vision model will reject.
                "maxImages": p.get("maxImages"),
                "defaultPrimary": p.get("defaultPrimary", False),
                "defaultSecondary": p.get("defaultSecondary", False),
                "defaultVisionPrimary": p.get("defaultVisionPrimary", False),
                "defaultVisionSecondary": p.get("defaultVisionSecondary", False),
                "defaultModel": p.get("defaultModel"),
                "defaultVisionModel": p.get("defaultVisionModel"),
                # Keep legacy default for backward compatibility
                "default": p.get("defaultPrimary", False)
            }
            for p in providers
        ]
        return client_safe_providers
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="ai_providers.json not found")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading provider config: {e}")

@router.get("/api/ai-providers/full")
async def get_ai_providers_full():
    """
    Returns the full ai_providers.json INCLUDING API keys.
    Used for the advanced configuration UI.
    """
    try:
        if not os.path.exists("ai_providers.json"):
             if os.path.exists("ai_providers.example.json"):
                shutil.copy("ai_providers.example.json", "ai_providers.json")
             else:
                return []
                
        async with aiofiles.open("ai_providers.json", "rb") as f:
            file_content = await f.read()
            return with_builtin_providers(orjson.loads(file_content))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error reading full provider config: {e}")

@router.post("/api/save-ai-providers")
async def save_ai_providers(request: SaveProvidersRequest):
    """Saves the full provider configuration to ai_providers.json."""
    try:
        async with aiofiles.open("ai_providers.json", "wb") as f:
            await f.write(orjson.dumps(request.providers, option=orjson.OPT_INDENT_2))
        return {"success": True, "message": "AI Providers saved successfully"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error saving provider config: {e}")

@router.get("/api/deepgram-key")
async def get_deepgram_key():
    """Retrieves the current DEEPGRAM_API_KEY from .env."""
    key = env_manager.get_value("DEEPGRAM_API_KEY")
    return {"key": key or ""}

@router.post("/api/save-deepgram-key")
async def save_deepgram_key(request: SaveKeyRequest):
    """Updates the DEEPGRAM_API_KEY in the .env file."""
    try:
        success = env_manager.update_key("DEEPGRAM_API_KEY", request.key)
        if success:
            settings.DEEPGRAM_API_KEY = request.key.strip()
            return {"success": True, "message": "Deepgram API key saved successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to update .env file")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error saving Deepgram key: {e}")

@router.post("/api/verify-provider")
async def verify_ai_provider(request: ProviderVerifyRequest):
    """
    Verifies a connection to the selected AI provider.
    Tries all available apiKeys if the first one fails.
    """
    try:
        async with aiofiles.open("ai_providers.json", "rb") as f:
            file_content = await f.read()
            providers = with_builtin_providers(orjson.loads(file_content))
        
        provider_config = next((p for p in providers if p["name"] == request.name), None)

        if not provider_config:
            raise HTTPException(status_code=404, detail=f"Provider '{request.name}' not found.")

        # Get all usable keys (blank/placeholder entries filtered out)
        if is_local_provider(provider_config.get("baseURL")):
            return await get_local_provider_status(provider_config["baseURL"])
        api_keys = resolve_provider_keys(provider_config)
        if not api_keys:
            print(f"⚠️ No usable API key configured for {request.name}")
            return {"success": False, "error": "No API key configured for this provider."}

        # Try each key until one works
        for i, key in enumerate(api_keys):
            is_valid = await verify_provider_connection(
                base_url=provider_config.get("baseURL"),
                api_key=key,
                model_name=request.model
            )
            if is_valid:
                return {"success": True}
            print(f"⚠️ Key {i+1}/{len(api_keys)} failed for {request.name}, trying next...")
        
        return {"success": False}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to verify provider: {e}")

@router.post("/api/verify-vision-provider")
async def verify_vision_ai_provider(request: ProviderVerifyRequest):
    """
    Verifies a connection to the selected vision AI provider.
    Tries all available apiKeys if the first one fails.
    """
    try:
        async with aiofiles.open("ai_providers.json", "rb") as f:
            file_content = await f.read()
            providers = with_builtin_providers(orjson.loads(file_content))
        
        provider_config = next((p for p in providers if p["name"] == request.name), None)

        if not provider_config:
            raise HTTPException(status_code=404, detail=f"Provider '{request.name}' not found.")

        if not provider_config.get("supportsVision", False):
            raise HTTPException(status_code=400, detail=f"Provider '{request.name}' does not support vision.")

        # Check if model exists in visionModels and extract model config (handle both string and object formats)
        vision_models = provider_config.get("visionModels", [])
        model_config = None
        
        for vision_model in vision_models:
            if isinstance(vision_model, str) and vision_model == request.model:
                model_config = {"modelName": vision_model}  # Normalize to dict
                break
            elif isinstance(vision_model, dict) and vision_model.get("modelName") == request.model:
                model_config = vision_model
                break
        
        if not model_config:
            raise HTTPException(status_code=400, detail=f"Model '{request.model}' is not a vision model for '{request.name}'.")

        # Get all usable keys (blank/placeholder entries filtered out)
        if is_local_provider(provider_config.get("baseURL")):
            return await get_local_provider_status(provider_config["baseURL"])
        api_keys = resolve_provider_keys(provider_config)
        if not api_keys:
            print(f"⚠️ No usable vision API key configured for {request.name}")
            return {"success": False, "error": "No API key configured for this provider."}

        # Try each key until one works
        for i, key in enumerate(api_keys):
            is_valid = await verify_vision_provider_connection(
                base_url=provider_config.get("baseURL"),
                api_key=key,
                model_name=request.model,
                request_params=model_config.get("requestParams")
            )
            if is_valid:
                return {"success": True}
            print(f"⚠️ Vision key {i+1}/{len(api_keys)} failed for {request.name}, trying next...")
        
        return {"success": False}

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to verify vision provider: {e}")

@router.get("/api/transparency")
async def get_transparency():
    """Get current window transparency information"""
    return window_manager.get_transparency_info()

@router.post("/api/transparency")
async def set_transparency(request: TransparencyRequest):
    """Set window transparency (0.0 = transparent, 1.0 = opaque)"""
    success = window_manager.set_app_transparency(request.transparency)
    if success:
        return {
            "success": True,
            "transparency": request.transparency,
            "message": f"Transparency set to {request.transparency*100:.0f}%"
        }
    else:
        raise HTTPException(status_code=400, detail="Failed to set transparency")

@router.post("/api/transparency/percent")
async def set_transparency_percent(request: TransparencyPercentRequest):
    """Set window transparency as percentage (0 = transparent, 100 = opaque)"""
    success = window_manager.set_app_transparency_percent(request.percent)
    if success:
        return {
            "success": True,
            "percent": request.percent,
            "transparency": request.percent / 100.0,
            "message": f"Transparency set to {request.percent}%"
        }
    else:
        raise HTTPException(status_code=400, detail="Failed to set transparency")

@router.post("/api/transparency/presets/transparent")
async def make_transparent():
    """Make the window barely visible (10% opacity)"""
    success = window_manager.make_app_transparent()
    if success:
        return {"success": True, "message": "Window set to low opacity mode (10% opacity)"}
    else:
        raise HTTPException(status_code=400, detail="Failed to set transparency")

@router.post("/api/transparency/presets/semi-transparent")
async def make_semi_transparent():
    """Make window semi-transparent (70% opacity)"""
    success = window_manager.make_app_semi_transparent()
    if success:
        return {"success": True, "message": "Window set to semi-transparent (70% opacity)"}
    else:
        raise HTTPException(status_code=400, detail="Failed to set transparency")

@router.post("/api/transparency/presets/opaque")
async def make_opaque():
    """Make window fully opaque (100% opacity)"""
    success = window_manager.make_app_opaque()
    if success:
        return {"success": True, "message": "Window set to opaque (100% opacity)"}
    else:
        raise HTTPException(status_code=400, detail="Failed to set transparency")

