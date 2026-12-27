import os
import sys
import time
from pathlib import Path
from authority.record import Register, Entrance
from authority.codec import encode, parse, private_read, write_new


class Interrupted(Register):
    def _append(self,*args):
        super()._append(*args)
        os._exit(71)


class LostReply(Register):
    def _retain(self,*args):
        os._exit(72)


def main():
    path=Path(sys.argv[1]).resolve()
    password=sys.stdin.buffer.readline().strip()
    mode=sys.argv[2]
    cls={'crash':Interrupted,'no-reply':LostReply}.get(mode,Register)
    r=cls(path,password)
    if mode=='audit':
        result=r.audit()
    elif mode=='race':
        request=parse(private_read(Path(sys.argv[3])))
        gate=Path(sys.argv[4])
        write_new(gate.with_name(sys.argv[5]),b'ready')
        deadline=time.monotonic()+30
        while not gate.exists():
            if time.monotonic()>deadline:
                raise SystemExit(11)
            time.sleep(.005)
        result=r.submit(request)
    else:
        result=r.submit(parse(private_read(Path(sys.argv[3]))))
    print(encode(result).decode())


if __name__=='__main__':
    main()
