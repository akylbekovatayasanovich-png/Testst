"""Support both legacy Blender actions and slotted layer-based actions."""
def iter_curves(animated):
    data = animated.animation_data
    if data is None or data.action is None:
        return
    action = data.action
    slot = getattr(data, 'action_slot', None)
    if slot is not None and hasattr(action, 'layers'):
        for layer in action.layers:
            for strip in layer.strips:
                lookup = getattr(strip, 'channelbag', None)
                bag = lookup(slot) if lookup is not None else None
                if bag is not None:
                    yield from bag.fcurves
        return
    yield from getattr(action, 'fcurves', ())
