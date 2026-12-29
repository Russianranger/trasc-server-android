"""Apply only to the separate linked-client PRoot build."""
import sys
from pathlib import Path
d = Path(sys.argv[1])/'src/syscall'
p = d/'enter.c'
s = p.read_text()
anchor = 'static int translate_path2(Tracee *tracee,'
end = '\treturn set_sysarg_path(tracee, new_path, reg);'
if '#include "sd-view.h"' not in s:
    if s.count(anchor) != 1 or end not in s.split(anchor)[1].split('\n}')[0]:
        raise SystemExit("PRoot translator changed")
    s = s.replace(anchor, '#include "sd-view.h"\n'+anchor).replace(end,
        '\tstatus = sd_translate(tracee, new_path);\n\tif (status < 0) return status;\n'+end, 1)
    p.write_text(s)
(d/'sd-view.h').write_bytes((Path(__file__).resolve().parents[1]/'native/sd-view.h').read_bytes())
