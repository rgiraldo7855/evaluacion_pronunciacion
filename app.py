import os
import gradio as gr
import numpy as np
from datetime import datetime, timedelta, timezone
from scipy.io.wavfile import write
import tempfile
import shutil
import traceback
from gtts import gTTS
import psutil
import json

from analyzer import evaluate_audio_file, save_result_record, RESULT_TXT

# =============================================================
# 📁 RUTAS Y CONFIGURACIÓN
# =============================================================
DATA_DIR = "data"
TEXTS_DIR = "texts"
os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(TEXTS_DIR, exist_ok=True)

USUARIOS_FILE = os.path.join(DATA_DIR, "usuarios.json")
ACCESOS_LOG = os.path.join(DATA_DIR, "accesos.log")

# =============================================================
# 👤 SISTEMA DE USUARIOS
# =============================================================
def cargar_usuarios():
    if not os.path.exists(USUARIOS_FILE):
        admin_default = [{"usuario": "Ruben", "clave": "123", "rol": "admin"}]
        with open(USUARIOS_FILE, "w", encoding="utf-8") as f:
            json.dump(admin_default, f, ensure_ascii=False, indent=2)
        return admin_default
    with open(USUARIOS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)

def guardar_usuarios(data):
    with open(USUARIOS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def verificar_login(usuario, clave):
    data = cargar_usuarios()
    for u in data:
        if u["usuario"].lower() == usuario.lower() and u["clave"] == clave:
            registrar_evento(usuario, "login")
            return True, u["rol"]
    return False, ""

def registrar_usuario(usuario, clave, rol="student"):
    data = cargar_usuarios()
    if any(u["usuario"].lower() == usuario.lower() for u in data):
        return False, "❌ El usuario ya existe."
    data.append({"usuario": usuario, "clave": clave, "rol": rol})
    guardar_usuarios(data)
    registrar_evento(usuario, "registro")
    return True, f"✅ Usuario '{usuario}' registrado correctamente."

def registrar_evento(usuario, accion):
    with open(ACCESOS_LOG, "a", encoding="utf-8") as f:
        ahora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"{ahora} | {usuario} | {accion}\n")

# =============================================================
# ⚙️ UTILIDADES
# =============================================================
def list_texts():
    return sorted([f for f in os.listdir(TEXTS_DIR) if f.endswith(".txt")])

def load_text(filename):
    path = os.path.join(TEXTS_DIR, filename)
    return open(path, "r", encoding="utf-8").read() if os.path.exists(path) else ""

def tts_play(text):
    if not text.strip():
        return None
    t = gTTS(text=text, lang="en")
    tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
    t.save(tmp.name)
    return tmp.name

# =============================================================
# 🧩 EVALUACIÓN PRINCIPAL
# =============================================================
def process_evaluation(student_name, reference, audio_input, nivel_mcer):
    try:
        result = evaluate_audio_file(audio_input, reference, nivel_mcer)
        save_result_record(student_name, reference,
                           result["final_percent"],
                           result["grade_0_5"],
                           result["missing"])
        return result
    except Exception as e:
        traceback.print_exc()
        return {"error": str(e)}

# =============================================================
# 🔐 LOGIN DE GRADIO
# =============================================================
def validar_usuario(u, p):
    ok, rol = verificar_login(u, p)
    return ok

# =============================================================
# 🖥️ INTERFAZ PRINCIPAL
# =============================================================
with gr.Blocks(title="English Pronunciation Checker") as demo:
    gr.Markdown("## 🗣️ English Pronunciation Checker (Vosk)")
    gr.Markdown("Solo para uso de estudiantes autorizados.")
    
    student_name = gr.Textbox(label="Student name")
    nivel_mcer = gr.Dropdown(["A1","A2","B1","B2","C1","C2"], value="B1", label="CEFR Level")
    choice = gr.Dropdown(choices=list_texts(), label="Select text")
    custom_text = gr.Textbox(label="Or write your own", lines=5)
    load_btn = gr.Button("Load text")
    tts_btn = gr.Button("🔊 Listen")
    record = gr.Audio(label="🎙️ Record or upload your voice", type="filepath", max_length=60)
    eval_btn = gr.Button("✅ Evaluate pronunciation")
    
    ref_box = gr.Textbox(label="Reference", lines=4)
    result_percent = gr.Textbox(label="Final %")
    result_grade = gr.Textbox(label="Grade (0–5)")
    missing_box = gr.Textbox(label="Missing words", lines=4)
    result_link = gr.File(label="Download result")

    load_btn.click(fn=load_text, inputs=choice, outputs=custom_text)
    tts_btn.click(fn=tts_play, inputs=custom_text, outputs=gr.Audio(label="Native pronunciation"))

    def do_eval(name, ref, audio, nivel):
        r = process_evaluation(name, ref, audio, nivel)
        if "error" in r:
            return "", "", "", None
        missing_text = ", ".join(r["missing"])
        return f"{r['final_percent']:.2f}", f"{r['grade_0_5']:.2f}", missing_text, r["result_txt_path"]

    eval_btn.click(fn=do_eval,
                   inputs=[student_name, custom_text, record, nivel_mcer],
                   outputs=[result_percent, result_grade, missing_box, result_link])

# =============================================================
# 🌐 OBJETO WSGI
# =============================================================
app = gr.mount_gradio_app(app=None, blocks=demo, path="/", auth=validar_usuario)