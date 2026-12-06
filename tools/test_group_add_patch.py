"""Shift+number adds the current selection to control group N (creates it when empty).

Runs the real native routines (5297f0 group->selection, 529480 selection->group)
through the patch stub at .rally+2d00, on the 64-selection image.
"""
from pathlib import Path
import json, struct
from test_selection_patch import Case, S, G, P

BASE = 0xb80000; STUB = BASE+0x2d00
payload = Path('assets/rally.bin').read_bytes()

def group(c, n):
    count = c.get(G+n*0x108)
    members = [c.get(G+n*0x108+4+i*4) for i in range(64)]
    assert len([m for m in members if m]) == count
    return [m for m in members if m]

def select(c, units):
    c.run(0x52c6f0)
    for unit in units: c.run(0x52c690, (unit,))
    assert c.get(0x8dfbcc) == len(units)

def tests():
    image = P.get_memory_mapped_image()
    # The event-0x40 call site is the only caller redirected to the stub.
    assert image[0x118206:0x11820b] == bytes.fromhex('e8e5150100')
    hooks = json.loads(Path('dist/runtime/patches/metadata.json').read_text())['hooks']
    assert {'offset': 0x118206, 'target': STUB, 'expected': 'e8e5150100', 'kind': 'call'} in hooks
    assert payload[0x2d00:0x2d19].hex() == 'ff742404e8e76a9aff83c404ff742404e86b679aff83c404c3'
    # Empty group: Shift+2 creates it from the selection.
    c = Case(); units = c.units
    select(c, units[:5]); c.run(STUB, (2,)); assert group(c, 2) == units[:5]
    # Existing group: the newly selected units join, nobody is dropped, no duplicates.
    select(c, units[10:14]); c.run(STUB, (2,))
    assert sorted(group(c, 2)) == sorted(units[:5]+units[10:14]) and len(set(group(c, 2))) == 9
    # A unit already in the group is not stored twice.
    select(c, [units[0], units[20]]); c.run(STUB, (2,))
    assert sorted(group(c, 2)) == sorted(units[:5]+units[10:14]+[units[20]])
    # Other groups stay as they were; plain recall still returns the merged group.
    select(c, units[30:33]); c.run(0x529480, (5,)); select(c, units[40:42]); c.run(STUB, (2,))
    assert group(c, 5) == units[30:33] and len(group(c, 2)) == 12
    c.run(0x529670, (2,)); assert c.get(0x8dfbcc) == 12
    # Nothing selected: the group is left alone.
    c.run(0x52c6f0); c.run(STUB, (2,)); assert len(group(c, 2)) == 12
    # Never more than the 64 selectable units.
    c = Case(); select(c, c.units[:40]); c.run(0x529480, (1,)); select(c, c.units[30:64]); c.run(STUB, (1,))
    assert len(group(c, 1)) == 64 and len(set(group(c, 1))) == 64
    print('Shift+number group add: native routines passed')

if __name__ == '__main__':
    tests()
