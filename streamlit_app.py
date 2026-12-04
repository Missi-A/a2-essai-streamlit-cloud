"""Essai jetable : LibreOffice, Tesseract et polices fonctionnent-ils sur Streamlit Community Cloud ?"""
import os
import resource
import shutil
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import streamlit as st

ICI = Path(__file__).parent
st.set_page_config(page_title="Essai Cloud A2", layout="wide")
st.title("Essai Streamlit Cloud : LibreOffice, Tesseract, polices")


def run(cmd, timeout=60):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).strip() or f"(code {r.returncode})"
    except Exception as e:  # essai : on veut voir toutes les erreurs
        return f"ÉCHEC : {e!r}"


@st.cache_resource
def installer_polices():
    """Vilonti dans ~/.fonts, remplacement de Segoe UI Symbol, puis fc-cache (une fois par démarrage)."""
    fonts = Path.home() / ".fonts"
    fonts.mkdir(exist_ok=True)
    for f in (ICI / "fonts").glob("*.otf"):
        shutil.copy(f, fonts / f.name)
    conf = Path.home() / ".config" / "fontconfig"
    conf.mkdir(parents=True, exist_ok=True)
    shutil.copy(ICI / "fonts" / "99-segoe.conf", conf / "fonts.conf")
    return run(["fc-cache", "-f"])


def lire(path):
    try:
        return Path(path).read_text().strip()
    except OSError as e:
        return f"illisible : {e}"


st.header("1. Système et paquets")
st.code(installer_polices() or "fc-cache OK")
st.code("\n".join([
    "OS : " + lire("/etc/os-release").splitlines()[0],
    "soffice : " + (shutil.which("soffice") or "ABSENT"),
    run(["soffice", "--version"]) if shutil.which("soffice") else "",
    "tesseract : " + run(["tesseract", "--version"]).splitlines()[0],
    "langues tesseract : " + run(["tesseract", "--list-langs"]).replace("\n", " "),
    "Vilonti -> " + run(["fc-match", "Vilonti"]),
    "Calibri -> " + run(["fc-match", "Calibri"]),
    "Segoe UI Symbol -> " + run(["fc-match", "Segoe UI Symbol"]),
]))

st.header("2. Mémoire")
meminfo = {l.split(":")[0]: l.split(":")[1].strip() for l in lire("/proc/meminfo").splitlines() if ":" in l}
st.code("\n".join([
    f"MemTotal : {meminfo.get('MemTotal')}   MemAvailable : {meminfo.get('MemAvailable')}",
    "Limite cgroup v2 : " + lire("/sys/fs/cgroup/memory.max"),
    "Limite cgroup v1 : " + lire("/sys/fs/cgroup/memory/memory.limit_in_bytes"),
    "Mémoire de cette app (cgroup v2) : " + lire("/sys/fs/cgroup/memory.current"),
    f"RSS max du processus Streamlit : {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} Mo",
    "Disque /tmp : " + run(["df", "-h", "/tmp"]).splitlines()[-1],
]))

st.header("3. Conversion Word → PDF (LibreOffice)")
if st.button("Convertir les deux CV d'exemple", type="primary"):
    import pypdfium2 as pdfium

    for nom in ("court", "long"):
        with tempfile.TemporaryDirectory() as d:
            profil = f"file:///tmp/lo-{uuid.uuid4().hex}"  # un profil par appel : conversions simultanées possibles
            debut = time.time()
            sortie = run(["soffice", f"-env:UserInstallation={profil}", "--headless", "--convert-to", "pdf",
                          "--outdir", d, str(ICI / "exemples" / f"{nom}.docx")], timeout=90)
            duree = time.time() - debut
            pdf = Path(d) / f"{nom}.pdf"
            enfants = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024
            st.subheader(f"{nom}.docx : {duree:.1f} s, RSS max LibreOffice ≈ {enfants} Mo")
            st.code(sortie)
            if not pdf.exists():
                st.error("Pas de PDF produit.")
                continue
            doc = pdfium.PdfDocument(str(pdf))
            images = [doc[i].render(scale=1.3).to_pil() for i in range(len(doc))]
            st.download_button(f"Télécharger {nom}.pdf", pdf.read_bytes(), f"{nom}.pdf", key=f"dl_{nom}")
            for col, img in zip(st.columns(len(images)), images):
                col.image(img)
            if nom == "court":
                # OCR de la page rendue, comme pour un CV scanné
                import pytesseract
                debut = time.time()
                texte = pytesseract.image_to_string(doc[0].render(scale=2.5).to_pil(), lang="fra")
                st.caption(f"Tesseract (fra) : {time.time() - debut:.1f} s")
                st.code(texte[:600])
    st.caption("Mémoire de cette app après conversion (cgroup v2) : " + lire("/sys/fs/cgroup/memory.current"))
