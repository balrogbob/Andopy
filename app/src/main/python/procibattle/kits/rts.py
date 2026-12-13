"""The RTS kit: the original units, buildings and props (atlas layout "rts")."""

from .. import anim, buildings, props, units
from ..registry import register

_TAGS = {"tank": ("unit", "vehicle", "ground"), "plane": ("unit", "vehicle", "air"),
         "boat": ("unit", "vehicle", "naval"), "soldier": ("unit", "character", "infantry")}

for _kind, (_fn, _variants) in units.UNITS.items():
    register("rts", _kind, (lambda k: lambda v, s, **kw: units.build(k, v, s, **kw))(_kind), _variants,
             _TAGS[_kind], "rts", (lambda k: lambda v, s: anim.clips(k, v, s))(_kind),
             doc=f"{_kind}s")

register("rts", "building", lambda v, s, **kw: buildings.build(v, s, **kw), list(buildings.BUILDINGS),
         ("structure", "building"), "rts", lambda v, s: anim.clips("building", v, s),
         doc="bases, factories, defences and houses with construction stages and ruins")
register("rts", "prop", lambda v, s, **kw: props.build(v, s, **kw), list(props.PROPS),
         ("scenery", "prop"), "rts", lambda v, s: anim.clips("prop", v, s),
         doc="trees, rocks, resources, crates, barricades and debris")
