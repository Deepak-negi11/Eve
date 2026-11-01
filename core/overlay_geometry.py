"""Overlay placement in Cocoa points, including displays left/below the primary."""


def overlay_frame(bounds, width=760, height=620, margin=24):
    x, y, screen_width, screen_height = bounds
    inset = min(margin, screen_width / 10, screen_height / 10)
    width = min(width, screen_width - 2 * inset)
    height = min(height, screen_height - 2 * inset)
    return x + screen_width - width - inset, y + screen_height - height - inset, width, height
