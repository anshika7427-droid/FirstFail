"""Run a test manifest inside WASI, with read-only project and standard library mounts."""
import json
from pathlib import Path
import sys
import wasmtime as w

runtime = Path(__file__).parent / '.local' / 'wasi'


def run(folder, order):
    config = w.Config()
    config.cache = True
    config.consume_fuel = True
    engine = w.Engine(config)
    module = w.Module.from_file(engine, str(runtime / 'python.wasm'))
    wasi = w.WasiConfig()
    wasi.preopen_dir(str(runtime / 'lib'), '/lib', False)
    wasi.preopen_dir(str(folder), '/work', False)
    wasi.env = [('PYTHONHOME', '/'), ('PYTHONDONTWRITEBYTECODE', '1')]
    output = bytearray()
    def capture(data):
        if len(output) < 250000:
            output.extend(data[:250000-len(output)])
        return len(data)
    wasi.stdout_custom = capture
    wasi.stderr_custom = capture
    code = Path(__file__).with_name('guest.txt').read_text(encoding='utf8')
    wasi.argv = ['python', '-B', '-S', '-c', code, json.dumps(order)]
    with w.Store(engine) as store:
        store.set_limits(memory_size=192*1024*1024)
        store.set_fuel(30_000_000_000)
        store.set_wasi(wasi)
        linker = w.Linker(engine)
        linker.define_wasi()
        instance = linker.instantiate(store, module)
        try:
            instance.exports(store)['_start'](store)
        except w.ExitTrap as e:
            if e.code:
                raise ValueError(output.decode(errors='replace')[-900:])
    return json.loads(output.split(b'FFRESULT:')[-1])


if __name__ == '__main__':
    try:
        print(json.dumps(run(Path(sys.argv[1]), json.load(sys.stdin))))
    except Exception as exc:
        print(json.dumps({'error':str(exc)[:900]}))
