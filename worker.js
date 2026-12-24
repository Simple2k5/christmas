// Chạy Christmas.py bằng Pyodide (Python trong trình duyệt), tách khỏi giao diện.
const BASE = 'https://cdn.jsdelivr.net/pyodide/v0.28.0/full/';
let render, setName;

async function get(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error('thiếu file ' + path);
  return new Uint8Array(await r.arrayBuffer());
}

const ready = (async () => {
  importScripts(BASE + 'pyodide.js');
  const py = await loadPyodide({indexURL: BASE});
  await py.loadPackage(['numpy', 'Pillow']);
  py.FS.writeFile('Christmas.py', await get('Christmas.py'));
  py.FS.writeFile('DejaVuSansMono.ttf', await get('DejaVuSansMono.ttf'));
  py.runPython(`
import sys, types
sys.path.insert(0, '.')
# Trình duyệt không có cửa sổ tkinter; trang web lo phần giao diện.
sys.modules['tkinter'] = types.ModuleType('tkinter')
import Christmas as xmas

card = None

def set_name(name):
    global card
    card = xmas.Christmas(f"MERRY CHRISTMAS, {name.upper()}!" if name else "MERRY CHRISTMAS!")

def render(t):
    return card.frame(t, False).convert('RGBA').tobytes()
`);
  setName = py.globals.get('set_name');
  render = py.globals.get('render');
  postMessage({type: 'ready'});
})();

ready.catch(e => postMessage({type: 'error', message: e.message}));

onmessage = async ({data}) => {
  try {
    await ready;
    if (data.type === 'name') return setName(data.name);
    const proxy = render(data.t);
    const pixels = proxy.toJs();
    proxy.destroy();
    postMessage({type: 'frame', pixels: pixels.buffer}, [pixels.buffer]);
  } catch (e) {
    postMessage({type: 'error', message: e.message});
  }
};
