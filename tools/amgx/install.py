"""Install the pinned CUDA 12 build locally in AeroUbuntu without changing the system."""
import ctypes,zipfile,tarfile,io,hashlib,sys
from pathlib import Path
root=Path.home()/'aero-gpu/amgx'
root.mkdir(exist_ok=True)
path=Path(sys.argv[1])
with path.open('rb') as f:
    if hashlib.file_digest(f,'sha256').hexdigest() not in ('ee165ffe305ae5776315e8c343e05d10a9e149670989fce0acb7ecfd9c8c9142','bc545bdea1e146d7315b66941f945d896fdf96d337b0a23dde90694b8aa5cd65'):
        raise ValueError('Unexpected conda package')
with zipfile.ZipFile(path) as f:
    x=f.read(next(k for k in f.namelist() if k.startswith('pkg-')))
    lib=ctypes.CDLL('libzstd.so.1')
    buf=ctypes.create_string_buffer(1024**3)
    n=lib.ZSTD_decompress(buf,len(buf),x,len(x))
    if n<=0:raise ValueError('Invalid zstd archive')
    with tarfile.open(fileobj=io.BytesIO(buf[:n])) as tf:tf.extractall(root,filter='data')

