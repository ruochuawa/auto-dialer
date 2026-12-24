"""把号码写进第二版拨号机的仿真工程：自动拨好 80 个小开关，另存成一个新工程。

用法：
    python set_number.py 12345678901
    python set_number.py 12345678901 别的文件名.pdsprj

号码 1 到 15 位，只能是数字。只改开关的开合，电路不动，也不改原来的工程。
只用 Python 自带的库。先关掉 Proteus 里打开的同名工程再运行。
"""
import re
import sys
import zipfile
from pathlib import Path

TEMPLATE = Path(__file__).with_name('auto-dialer-v2.pdsprj')
DEFAULT_OUT = 'my-number.pdsprj'
LONGEST = 15
DATA_ROWS = (32, 48, 64, 80)    # 四排数据开关，依次是二进制的 1、2、4、8
END_ROW = 16                    # 管位数的那一排
# 开关的开合在工程里存了两份：原理图一份，网表一份。两份都要改。
# 名字前面的一个字节是长度，3 是 SW1 到 SW9，4 是 SW10 到 SW81；名字后面紧跟坐标，不能靠“后面不是数字”来断开
NAME = rb'(?:\x03SW(\d)|\x04SW(\d\d))'
SWITCH = {
    'ROOT.DSN': re.compile(rb'\xff' + NAME + rb'.*?\{STATE=([01])\}', re.S),
    'ROOT.CDB': re.compile(NAME + rb'\x07SW-SPST.*?\{STATE=([01])\}', re.S),
}


def switches_for(number):
    """号码 -> {开关编号: 1 闭合 / 0 断开}。第 k 位在每一排里是“排尾编号减 k”。"""
    if not re.fullmatch(r'[0-9]{1,%d}' % LONGEST, number):
        raise ValueError(f'号码要是 1 到 {LONGEST} 位数字')
    state = {n: 0 for n in range(END_ROW + 1, DATA_ROWS[-1] + 1)}
    state.update({n: 1 for n in range(1, END_ROW + 1)})
    state[END_ROW - len(number)] = 0    # 读到断开的这一个，下一拍回到开头
    for k, digit in enumerate(number, 1):
        for bit, row in enumerate(DATA_ROWS):
            state[row - k] = int(digit) >> bit & 1
    return state


def number_from(state):
    """反过来，从开关读出号码，用来核对。"""
    length = next(k for k in range(1, END_ROW) if not state[END_ROW - k])
    return ''.join(str(sum(state[row - k] << bit for bit, row in enumerate(DATA_ROWS))) for k in range(1, length + 1))


def read_switches(name, data):
    found = {int(m[1] or m[2]): int(m[3]) for m in SWITCH[name].finditer(data)}
    if sorted(found) != list(range(1, 82)):
        raise ValueError(f'{name} 里没找全 81 个开关，这个工程可能被改过')
    return found


def write_switches(name, data, state):
    read_switches(name, data)
    out = bytearray(data)
    for m in SWITCH[name].finditer(data):
        switch = int(m[1] or m[2])
        if switch in state:
            out[m.start(3)] = ord('0') + state[switch]
    return bytes(out)


def set_number(number, out, template=TEMPLATE):
    state = switches_for(number)
    out = Path(out)
    if out.exists():
        raise ValueError(f'{out} 已经有了，换个名字或者先删掉它')
    with zipfile.ZipFile(template) as src:
        files = [(info, src.read(info)) for info in src.infolist()]
    files = [(i, write_switches(i.filename, d, state) if i.filename in SWITCH else d) for i, d in files]
    for info, data in files:
        if info.filename in SWITCH and number_from(read_switches(info.filename, data)) != number:
            raise ValueError('核对没通过，没有写出文件')
    with zipfile.ZipFile(out, 'x') as dst:
        for info, data in files:
            dst.writestr(info, data)


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    target = sys.argv[2] if len(sys.argv) == 3 else DEFAULT_OUT
    try:
        set_number(sys.argv[1], target)
    except (ValueError, OSError) as error:
        sys.exit(f'没写成：{error}')
    print(f'写好了：{target}。用 Proteus 打开，运行仿真，再点一下总开关 SW81。')
