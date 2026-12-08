"""DP27/28 codec ported from the accepted research reference."""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class MusicFrame:
    mode: int
    hue: int
    saturation: int = 1000
    value: int = 300
    brightness: int = 0
    temperature: int = 0

    def __post_init__(self):
        for name, maximum in [('mode', 1), ('hue', 360), ('saturation', 1000),
                              ('value', 1000), ('brightness', 1000), ('temperature', 1000)]:
            v = getattr(self, name)
            if type(v) is not int or not 0 <= v <= maximum:
                raise ValueError(f'{name}: integer 0..{maximum} required')

    def encode(self):
        return str(self.mode) + ''.join(f'{v:04x}' for v in (self.hue, self.saturation,
                          self.value, self.brightness, self.temperature))

    @classmethod
    def decode(cls, payload):
        if not isinstance(payload, str) or not re.fullmatch(r'[01][0-9a-fA-F]{20}', payload):
            raise ValueError('Expected mode digit followed by 20 hex characters')
        return cls(int(payload[0]), *(int(payload[i:i+4], 16) for i in range(1,21,4)))
