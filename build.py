"""Build the Windows x64 folder and ZIP from a clean staging directory."""
import os
from pathlib import Path
import sys
import shutil
import subprocess
import tempfile
import zipfile
import PIL
from artwork import icon

ROOT=Path(__file__).resolve().parent
BASE=Path(sys.base_prefix)
DIST=ROOT/"dist"/"releases"
WORK=ROOT/"build"
MODULES=("main","artwork","workspace","panels","painting","cover","portrait","image_io","win_drop","operations","tools_ui")
IGNORE=shutil.ignore_patterns("__pycache__","test","tests","_avif*.pyd","_imagingft*.pyd",
    "_imagingcms*.pyd","_test*.pyd","_ctypes_test.pyd","_sqlite3*","sqlite3*","_ssl.pyd",
    "libssl*.dll","libcrypto*.dll","_hashlib.pyd","tix*","demo","demos","tzdata","nmake",
    "*.lib","*.ico","*.cat")


def copy_runtime(runtime):
    runtime.mkdir(parents=True)
    for name in ("pythonw.exe","python3.dll","python312.dll","vcruntime140.dll",
                 "vcruntime140_1.dll","LICENSE.txt"):
        shutil.copy2(BASE/name,runtime)
    for name in ("DLLs","tcl"):
        shutil.copytree(BASE/name,runtime/name,ignore=IGNORE)
    # Keep native extensions on disk, consolidate Python sources for USB storage.
    skip={"__pycache__","site-packages","test","tests","idlelib","ensurepip","venv","turtledemo",
          "unittest","pydoc_data","sqlite3","distutils","lib2to3"}
    with zipfile.ZipFile(runtime/"python312.zip","w",zipfile.ZIP_DEFLATED,compresslevel=6) as lib:
        for folder,dirs,files in os.walk(BASE/"Lib"):
            dirs[:]=[d for d in dirs if d not in skip]
            for filename in files:
                if filename.endswith(".py"):
                    source=Path(folder)/filename
                    lib.write(source,source.relative_to(BASE/"Lib"))
    site=Path(PIL.__file__).parent.parent
    for dep in [site/"PIL",*site.glob("pillow*.dist-info"),*site.glob("pillow.libs")]:
        shutil.copytree(dep,runtime/"Lib"/dep.name,ignore=IGNORE)
    for name in MODULES:
        shutil.copy2(ROOT/(name+".py"),runtime)
    # Keep imports inside the portable folder even on machines with Python installed.
    (runtime/"python312._pth").write_text("python312.zip\nDLLs\nLib\n.\n",encoding="ascii")


def build():
    if sys.version_info[:2]!=(3,12) or sys.platform!="win32" or sys.maxsize<2**32:
        raise SystemExit("请使用 Windows x64 Python 3.12 构建。")
    DIST.mkdir(parents=True,exist_ok=True)
    WORK.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=WORK) as tmp:
        stage=Path(tmp)
        bundle=stage/"release"
        app=bundle/"ImageShop"
        copy_runtime(app/"_internal")
        ico=stage/"ImageShop.ico"
        icon("logo",128).save(ico,format="ICO",sizes=[(i,i) for i in (16,24,32,48,64,128)])
        compiler=Path(os.environ["SystemRoot"])/"Microsoft.NET"/"Framework64"/"v4.0.30319"/"csc.exe"
        subprocess.run([str(compiler),"/nologo","/target:winexe","/platform:x64","/codepage:65001",
                        "/win32icon:"+str(ico),"/out:"+str(app/"ImageShop.exe"),
                        str(ROOT/"launcher.cs")],check=True)
        # Publish only after verifying the whole ZIP. A failed build must not
        # occupy a version number or leave a partial release for users to run.
        major,minor,patch=map(int,(ROOT/"version.txt").read_text(encoding="utf-8-sig").strip().split("."))
        while True:
            version=f"{major}.{minor}.{patch}"
            target=DIST/("v"+version)
            if target.exists():
                patch+=1
                continue
            (app/"_internal"/"version.txt").write_text(version,encoding="utf8")
            archive=Path(shutil.make_archive(str(stage/("ImageShop-v"+version+"-win64")),"zip",bundle,"ImageShop"))
            with zipfile.ZipFile(archive) as package:
                expected={p.relative_to(bundle).as_posix() for p in app.rglob("*") if p.is_file()}
                actual={p.filename for p in package.infolist() if not p.is_dir()}
                if expected!=actual or package.testzip() is not None:
                    raise ValueError("便携包校验失败。")
            packed=bundle/archive.name
            archive.rename(packed)
            try:
                bundle.rename(target)
            except FileExistsError:
                # Another build may have completed during compression.
                packed.unlink()
                patch+=1
                continue
            print("ImageShop v"+version,target)
            return target


if __name__=="__main__":
    build()



