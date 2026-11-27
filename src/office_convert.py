"""Mise à jour de la table des matières et export PDF via LibreOffice (UNO).

Si UNO n'est pas disponible, repli sur `soffice --convert-to pdf` (la table des
matières devra alors être mise à jour dans Word : clic droit > Mettre à jour).
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def _soffice():
    for c in ("soffice", "libreoffice"):
        if shutil.which(c):
            return shutil.which(c)
    return None


def update_and_export(docx: Path) -> Path | None:
    exe = _soffice()
    if exe is None:
        print("LibreOffice introuvable : ouvrir le DOCX dans Word, mettre à jour la table des matières, "
              "puis Fichier > Exporter > PDF.")
        return None
    pdf = docx.with_suffix(".pdf")
    try:
        import uno  # noqa: F401
        from com.sun.star.beans import PropertyValue  # type: ignore
    except Exception:
        uno = None
    if uno is not None:
        profile = tempfile.mkdtemp()
        port = 2002 + os.getpid() % 1000
        proc = subprocess.Popen([exe, "--headless", "--invisible", "--norestore", "--nologo",
                                 f"-env:UserInstallation=file://{profile}",
                                 f"--accept=socket,host=127.0.0.1,port={port};urp;"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            import uno as _uno
            local = _uno.getComponentContext()
            resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
            ctx = None
            for _ in range(60):
                try:
                    ctx = resolver.resolve(f"uno:socket,host=127.0.0.1,port={port};urp;StarOffice.ComponentContext")
                    break
                except Exception:
                    time.sleep(0.5)
            if ctx is None:
                raise RuntimeError("LibreOffice ne répond pas")
            desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)

            def prop(n, v):
                p = PropertyValue(); p.Name, p.Value = n, v; return p

            url = _uno.systemPathToFileUrl(str(docx.resolve()))
            doc = desktop.loadComponentFromURL(url, "_blank", 0, (prop("Hidden", True),))
            idx = doc.getDocumentIndexes()
            for i in range(idx.getCount()):
                idx.getByIndex(i).update()
            doc.refresh()
            doc.storeToURL(url, (prop("FilterName", "MS Word 2007 XML"),))          # DOCX avec TDM remplie
            doc.storeToURL(_uno.systemPathToFileUrl(str(pdf.resolve())), (prop("FilterName", "writer_pdf_Export"),))
            doc.close(True)
            print(f"PDF : {pdf.name} (table des matières mise à jour)")
            return pdf
        except Exception as e:  # repli
            print("UNO a échoué, conversion simple :", e)
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except Exception:
                proc.kill()
            shutil.rmtree(profile, ignore_errors=True)
    subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", str(docx.parent), str(docx)],
                   check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return pdf if pdf.exists() else None


if __name__ == "__main__":
    update_and_export(Path(sys.argv[1]))
