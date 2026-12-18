"""Generate one C object for interface artwork unknown to older updaters."""
from pathlib import Path
import sys

with Path(sys.argv[1]).open('w', encoding='ascii', newline='\n') as out:
    out.write('#include <stddef.h>\n')
    for path in map(Path, sys.argv[2:]):
        symbol = 'modern_' + path.stem.replace('-', '_') + '_png'
        data = path.read_bytes()
        out.write(f'const unsigned char {symbol}[] = {{\n')
        for i in range(0, len(data), 32):
            out.write(','.join(map(str, data[i:i+32])) + ',\n')
        out.write(f'}};\nconst size_t {symbol}_size = sizeof({symbol});\n')
