import threading
import webbrowser
import json
import os
from datetime import datetime
from flask import Flask, render_template_string, jsonify, request, session, redirect, url_for, send_from_directory
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import time
import re

app = Flask(__name__)
app.secret_key = 'super_secreto_random_key'

# CONFIGURACIÓN
DB_FILE = "base_datos.json"
SCHEDULER_FILE = "config_scheduler.json"
ADMIN_USER = "ALEJSALAZAR"
ADMIN_PASS = "Aj17694$sr448"

# Estado global del escáner
SCAN_STATUS = {
    "percent": 0,
    "message": "Esperando...",
    "is_running": False
}

URLS = {
    "all": "https://www.xbox.com/es-AR/games/browse",
    "deals": "https://www.xbox.com/es-AR/games/browse/DynamicChannel.GameDeals",
    "top": "https://www.xbox.com/es-AR/games/browse/DynamicChannel.TopPaidGames",
    "series": "https://www.xbox.com/es-AR/games/browse?PlayWith=XboxSeriesX%7CS",
    "one": "https://www.xbox.com/es-AR/games/browse?PlayWith=XboxOne",
    "pc": "https://www.xbox.com/es-AR/games/browse?PlayWith=PC"
}

CATEGORIES_KEYS = ["all", "deals", "top", "series", "one", "pc"]

# ==========================================
# 1. GESTIÓN DE DATOS Y CONFIGURACIÓN
# ==========================================
def init_db():
    if not os.path.exists(DB_FILE):
        structure = { key: {"date": "Sin datos", "type": "-", "count": 0, "games": []} for key in CATEGORIES_KEYS }
        with open(DB_FILE, 'w', encoding='utf-8') as f:
            json.dump(structure, f)

def load_db():
    init_db()
    try:
        with open(DB_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except: return {}

def update_db(category, new_games, update_type="Manual"):
    data = load_db()
    current_list = data.get(category, {}).get("games", [])
    game_map = {g['titulo']: g for g in current_list}
    
    count_new = 0
    for game in new_games:
        if game['titulo'] not in game_map:
            count_new += 1
        game_map[game['titulo']] = game
    
    final_list = list(game_map.values())
    
    data[category] = {
        "date": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "type": update_type,
        "count": len(final_list),
        "games": final_list
    }
    
    with open(DB_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)
        
    return len(final_list), count_new

# --- GESTIÓN DEL SCHEDULER ---
def load_scheduler_config():
    default_config = {
        "frequency": "daily", # daily, weekly, monthly
        "time": "12:00",
        "days": ["0","1","2","3","4","5","6"], # 0=Lunes, 6=Domingo (Todos por defecto)
        "categories": ["all", "deals", "top", "series", "one", "pc"] # Todas por defecto
    }
    
    if not os.path.exists(SCHEDULER_FILE):
        with open(SCHEDULER_FILE, 'w', encoding='utf-8') as f:
            json.dump(default_config, f)
        return default_config
    
    try:
        with open(SCHEDULER_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    except:
        return default_config

def save_scheduler_config(config):
    with open(SCHEDULER_FILE, 'w', encoding='utf-8') as f:
        json.dump(config, f, indent=4)

# ==========================================
# 2. VISTAS HTML
# ==========================================

HTML_LANDING = """
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Xbox Tracker - Inicio</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css">
    <style>
        :root { --bg: #121212; --text: #fff; --card: #1f1f1f; --border: #333; }
        body.light { --bg: #f8f9fa; --text: #212529; --card: #ffffff; --border: #dee2e6; }
        
        body { background-color: var(--bg); color: var(--text); font-family: 'Segoe UI', sans-serif; min-height: 100vh; transition: 0.3s; }
        .hero { display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 100vh; text-align: center; padding: 50px 20px; }
        .brand { font-size: 3rem; font-weight: 800; color: #107c10; margin-bottom: 40px; text-shadow: 0 0 20px rgba(16,124,16,0.5); }
        
        .card-option { 
            background: var(--card); border: 1px solid var(--border); border-radius: 15px; padding: 25px; 
            width: 100%; height: 100%; transition: 0.3s; cursor: pointer; text-decoration: none; color: var(--text); 
            display: flex; flex-direction: column; align-items: center; justify-content: center;
        }
        .card-option:hover { transform: translateY(-10px); border-color: #107c10; box-shadow: 0 10px 30px rgba(0,0,0,0.2); color: #107c10; }
        .icon-opt { font-size: 2.5rem; margin-bottom: 15px; }
        
        .img-opt { height: 50px; object-fit: contain; margin-bottom: 15px; filter: grayscale(100%) brightness(200%); transition: 0.3s; }
        .card-option:hover .img-opt { filter: none; }
        body.light .img-opt { filter: grayscale(100%); }
        body.light .card-option:hover .img-opt { filter: none; }

        .title-opt { font-weight: bold; font-size: 1.1rem; text-transform: uppercase; }

        .admin-btn { position: absolute; top: 20px; left: 20px; color: var(--text); font-size: 1.5rem; transition: 0.3s; cursor: pointer; opacity: 0.5; }
        .admin-btn:hover { color: #107c10; opacity: 1; }
        
        .theme-corner { position: absolute; top: 20px; right: 20px; font-size: 1.5rem; cursor: pointer; color: var(--text); transition: 0.3s; }
        .theme-corner:hover { color: #107c10; }
    </style>
</head>
<body>
    <a href="/admin" class="admin-btn" title="Panel Administrador"><i class="bi bi-shield-lock-fill"></i></a>
    <div class="theme-corner" id="theme-toggle" title="Cambiar Tema"><i class="bi bi-moon-stars-fill" id="theme-icon"></i></div>

    <div class="container hero">
        <div class="brand"><i class="bi bi-xbox"></i> Xbox Tracker Argentina</div>
        <h5 class="mb-5 opacity-75">Selecciona una biblioteca para explorar</h5>
        
        <div class="row w-100 g-4" style="max-width: 1000px;">
            <div class="col-md-4"><a href="/dashboard?cat=all" class="card-option"><i class="bi bi-collection-play-fill icon-opt"></i><span class="title-opt">Todos los Juegos</span></a></div>
            <div class="col-md-4"><a href="/dashboard?cat=deals" class="card-option"><i class="bi bi-tags-fill icon-opt"></i><span class="title-opt">Ofertas</span></a></div>
            <div class="col-md-4"><a href="/dashboard?cat=top" class="card-option"><i class="bi bi-trophy-fill icon-opt"></i><span class="title-opt">Principales Pagos</span></a></div>
            
            <div class="col-md-4">
                <a href="/dashboard?cat=series" class="card-option">
                    <img src="/local-img/xbox_series.png" class="img-opt" alt="Series X|S" onerror="this.style.display='none'; this.nextElementSibling.style.display='block';">
                    <i class="bi bi-box-seam-fill icon-opt" style="display:none;"></i> <span class="title-opt">Xbox Series X|S</span>
                </a>
            </div>
            <div class="col-md-4">
                <a href="/dashboard?cat=one" class="card-option">
                    <img src="/local-img/xbox_one.png" class="img-opt" alt="Xbox One" onerror="this.style.display='none'; this.nextElementSibling.style.display='block';">
                    <i class="bi bi-box-fill icon-opt" style="display:none;"></i> <span class="title-opt">Xbox One</span>
                </a>
            </div>
            <div class="col-md-4"><a href="/dashboard?cat=pc" class="card-option"><i class="bi bi-pc-display icon-opt"></i><span class="title-opt">PC Windows</span></a></div>
        </div>
    </div>

    <script>
        const toggle = document.getElementById('theme-toggle');
        const icon = document.getElementById('theme-icon');
        let isLight = localStorage.getItem('theme') === 'light';

        function applyTheme() {
            document.body.classList.toggle('light', isLight);
            if(isLight) { icon.classList.replace('bi-moon-stars-fill', 'bi-sun-fill'); }
            else { icon.classList.replace('bi-sun-fill', 'bi-moon-stars-fill'); }
        }
        applyTheme();

        toggle.addEventListener('click', () => {
            isLight = !isLight;
            localStorage.setItem('theme', isLight ? 'light' : 'dark');
            applyTheme();
        });
    </script>
</body>
</html>
"""

HTML_LOGIN = """
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <title>Acceso Admin</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <style>
        body { background-color: #121212; color: white; height: 100vh; display: flex; align-items: center; justify-content: center; }
        .login-card { background: #1f1f1f; padding: 40px; border-radius: 10px; border: 1px solid #333; width: 100%; max-width: 400px; }
        .btn-xbox { background: #107c10; color: white; border: none; width: 100%; padding: 10px; border-radius: 5px; font-weight: bold; }
    </style>
</head>
<body>
    <div class="login-card">
        <h3 class="text-center mb-4 text-success">Panel Administrador</h3>
        {% if error %}<div class="alert alert-danger">{{ error }}</div>{% endif %}
        <form method="POST">
            <div class="mb-3"><label>Usuario</label><input type="text" name="username" class="form-control bg-dark text-white border-secondary" required></div>
            <div class="mb-3"><label>Contraseña</label><input type="password" name="password" class="form-control bg-dark text-white border-secondary" required></div>
            <button type="submit" class="btn-xbox">INGRESAR</button>
            <a href="/" class="d-block text-center mt-3 text-muted text-decoration-none">Volver al Inicio</a>
        </form>
    </div>
</body>
</html>
"""

HTML_ADMIN = """
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <title>Panel de Control</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css">
    <style>
        body { background-color: #121212; color: #e0e0e0; font-family: 'Segoe UI', sans-serif; }
        .admin-container { max-width: 900px; margin: 50px auto; background: #1a1a1a; padding: 30px; border-radius: 15px; border: 1px solid #333; }
        .btn-update { background: #107c10; color: white; font-weight: bold; padding: 15px; width: 100%; border: none; border-radius: 50px; font-size: 1.2rem; }
        .btn-update:hover { background: #0d630d; }
        .btn-update:disabled { background: #555; cursor: not-allowed; }
        
        .slider-box { background-color: #2c2c2c; border: 1px solid #444; border-radius: 10px; padding: 20px; margin-bottom: 20px; }
        .warning-box { display: none; background: #dc3545; color: white; padding: 15px; border-radius: 8px; font-weight: bold; text-align: center; border: 2px solid #ff6b6b; animation: pulse 2s infinite; }
        @keyframes pulse { 0% {transform: scale(1);} 50% {transform: scale(1.02);} 100% {transform: scale(1);} }
        
        .status-card { background: #252525; border-left: 5px solid #555; padding: 15px; margin-bottom: 10px; border-radius: 5px; display: flex; justify-content: space-between; align-items: center; }
        .status-card.auto { border-left-color: #ffc107; }
        .status-card.manual { border-left-color: #0d6efd; }
        .sc-title { font-weight: bold; font-size: 1.1rem; color: white; }
        .sc-info { color: #ccc; font-size: 0.9rem; }
        .badge-type { font-size: 0.8rem; padding: 5px 10px; border-radius: 4px; color: black; font-weight: bold; }
        .badge-manual { background: #0d6efd; color: white; }
        .badge-auto { background: #ffc107; }

        /* SCHEDULER STYLES */
        .scheduler-card { background-color: #252525; border: 1px solid #444; border-radius: 10px; padding: 20px; margin-bottom: 30px; }
        .day-check-label { cursor: pointer; user-select: none; margin-right: 15px; color: #aaa; }
        .day-check-input:checked + .day-check-label { color: #107c10; font-weight: bold; }
        .cat-check-label { color: #fff; font-size: 0.9rem; }
    </style>
</head>
<body>
    <div class="admin-container">
        <div class="d-flex justify-content-between align-items-center mb-4">
            <h2 class="text-success"><i class="bi bi-sliders"></i> Admin Dashboard</h2>
            <a href="/" class="btn btn-outline-light btn-sm">Salir</a>
        </div>
        
        <div class="card bg-dark border-secondary p-3 mb-4">
            <h5 class="text-success mb-3"><i class="bi bi-play-circle"></i> Actualización Manual</h5>
            
            <div class="row">
                <div class="col-md-6 mb-3">
                    <label class="form-label fw-bold text-white">Categoría:</label>
                    <select id="cat-select" class="form-select bg-dark text-white border-secondary">
                        <option value="all">TODOS LOS JUEGOS</option>
                        <option value="deals">OFERTAS</option>
                        <option value="top">PRINCIPALES PAGOS</option>
                        <option value="series">XBOX SERIES X|S</option>
                        <option value="one">XBOX ONE</option>
                        <option value="pc">PC WINDOWS</option>
                    </select>
                </div>
                <div class="col-md-6 mb-3">
                    <label class="form-label fw-bold text-white">Profundidad:</label>
                    <div class="d-flex align-items-center bg-secondary rounded p-1">
                        <input type="range" class="form-range mx-2" min="1" max="21" value="5" id="page-slider" oninput="updateSlider()">
                        <span class="badge bg-dark mx-2" id="page-val">5</span>
                    </div>
                </div>
            </div>
            
            <div id="warn-msg" class="warning-box mb-3">
                <i class="bi bi-exclamation-triangle-fill"></i> TARDARÁ MUCHO TIEMPO.
            </div>

            <button class="btn-update" id="btn-run" onclick="runUpdate()">
                <i class="bi bi-cloud-arrow-down-fill"></i> INICIAR AHORA
            </button>

            <div id="progress-container" class="mt-4" style="display:none;">
                <p class="text-center mb-1 text-white" id="progress-text">Iniciando...</p>
                <div class="progress" style="height: 25px;">
                    <div id="progress-bar" class="progress-bar progress-bar-striped progress-bar-animated bg-success" role="progressbar" style="width: 0%">0%</div>
                </div>
            </div>
            <div id="result-area" class="mt-3 text-center text-white fw-bold"></div>
        </div>

        <div class="scheduler-card">
            <h5 class="text-white mb-3 border-bottom border-secondary pb-2"><i class="bi bi-calendar-week"></i> Configuración de Actualización Automática</h5>
            
            <form id="scheduler-form">
                <div class="row mb-3">
                    <div class="col-md-6">
                        <label class="text-muted small">Frecuencia:</label>
                        <select class="form-select bg-dark text-white border-secondary" id="sched-freq">
                            <option value="daily">Diaria</option>
                            <option value="weekly">Semanal</option>
                            <option value="monthly">Mensual</option>
                        </select>
                    </div>
                    <div class="col-md-6">
                        <label class="text-muted small">Hora de Ejecución:</label>
                        <input type="time" class="form-control bg-dark text-white border-secondary" id="sched-time" value="12:00">
                    </div>
                </div>

                <div class="mb-3">
                    <label class="text-muted small d-block mb-2">Días Habilitados:</label>
                    <div class="d-flex flex-wrap">
                        <div class="form-check me-3"><input class="form-check-input day-check-input" type="checkbox" id="d0" value="0"><label class="form-check-label day-check-label" for="d0">Lun</label></div>
                        <div class="form-check me-3"><input class="form-check-input day-check-input" type="checkbox" id="d1" value="1"><label class="form-check-label day-check-label" for="d1">Mar</label></div>
                        <div class="form-check me-3"><input class="form-check-input day-check-input" type="checkbox" id="d2" value="2"><label class="form-check-label day-check-label" for="d2">Mié</label></div>
                        <div class="form-check me-3"><input class="form-check-input day-check-input" type="checkbox" id="d3" value="3"><label class="form-check-label day-check-label" for="d3">Jue</label></div>
                        <div class="form-check me-3"><input class="form-check-input day-check-input" type="checkbox" id="d4" value="4"><label class="form-check-label day-check-label" for="d4">Vie</label></div>
                        <div class="form-check me-3"><input class="form-check-input day-check-input" type="checkbox" id="d5" value="5"><label class="form-check-label day-check-label" for="d5">Sáb</label></div>
                        <div class="form-check me-3"><input class="form-check-input day-check-input" type="checkbox" id="d6" value="6"><label class="form-check-label day-check-label" for="d6">Dom</label></div>
                    </div>
                </div>

                <div class="mb-3">
                    <label class="text-muted small d-block mb-2">Bases de Datos a Actualizar:</label>
                    <div class="row g-2">
                        <div class="col-6 col-md-4"><div class="form-check"><input class="form-check-input cat-check" type="checkbox" id="c-all" value="all" checked><label class="form-check-label cat-check-label" for="c-all">Todos</label></div></div>
                        <div class="col-6 col-md-4"><div class="form-check"><input class="form-check-input cat-check" type="checkbox" id="c-deals" value="deals" checked><label class="form-check-label cat-check-label" for="c-deals">Ofertas</label></div></div>
                        <div class="col-6 col-md-4"><div class="form-check"><input class="form-check-input cat-check" type="checkbox" id="c-top" value="top" checked><label class="form-check-label cat-check-label" for="c-top">Top Pagos</label></div></div>
                        <div class="col-6 col-md-4"><div class="form-check"><input class="form-check-input cat-check" type="checkbox" id="c-series" value="series" checked><label class="form-check-label cat-check-label" for="c-series">Series X|S</label></div></div>
                        <div class="col-6 col-md-4"><div class="form-check"><input class="form-check-input cat-check" type="checkbox" id="c-one" value="one" checked><label class="form-check-label cat-check-label" for="c-one">Xbox One</label></div></div>
                        <div class="col-6 col-md-4"><div class="form-check"><input class="form-check-input cat-check" type="checkbox" id="c-pc" value="pc" checked><label class="form-check-label cat-check-label" for="c-pc">PC</label></div></div>
                    </div>
                </div>

                <div class="text-end">
                    <button type="button" class="btn btn-outline-success btn-sm" onclick="saveScheduler()">
                        <i class="bi bi-save"></i> Guardar Programación
                    </button>
                </div>
            </form>
        </div>

        <h5 class="mb-3 text-white border-bottom border-secondary pb-2">Estado Actual de Datos</h5>
        <div id="db-status-container" class="mb-5">
            <div class="text-center text-muted">Leyendo...</div>
        </div>
    </div>

    <script>
        document.addEventListener("DOMContentLoaded", () => {
            loadStatus();
            loadScheduler();
        });

        const NAMES = {
            "all": "TODOS LOS JUEGOS", "deals": "OFERTAS", "top": "TOP PAGOS",
            "series": "XBOX SERIES X|S", "one": "XBOX ONE", "pc": "PC WINDOWS"
        };

        // --- FUNCIONES SCHEDULER ---
        function loadScheduler() {
            fetch('/api/scheduler_config')
                .then(res => res.json())
                .then(data => {
                    document.getElementById('sched-freq').value = data.frequency;
                    document.getElementById('sched-time').value = data.time;
                    
                    // Dias
                    document.querySelectorAll('.day-check-input').forEach(cb => cb.checked = false);
                    data.days.forEach(d => {
                        const el = document.getElementById('d'+d);
                        if(el) el.checked = true;
                    });

                    // Categorias
                    document.querySelectorAll('.cat-check').forEach(cb => cb.checked = false);
                    data.categories.forEach(c => {
                        const el = document.getElementById('c-'+c);
                        if(el) el.checked = true;
                    });
                });
        }

        function saveScheduler() {
            const freq = document.getElementById('sched-freq').value;
            const time = document.getElementById('sched-time').value;
            
            const days = [];
            document.querySelectorAll('.day-check-input:checked').forEach(cb => days.push(cb.value));
            
            const cats = [];
            document.querySelectorAll('.cat-check:checked').forEach(cb => cats.push(cb.value));

            fetch('/api/save_scheduler', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    frequency: freq,
                    time: time,
                    days: days,
                    categories: cats
                })
            })
            .then(res => res.json())
            .then(data => {
                alert("Programación guardada. Se aplicará en el próximo ciclo.");
            });
        }

        // --- FUNCIONES EXISTENTES ---
        function loadStatus() {
            fetch('/api/db_status')
                .then(res => res.json())
                .then(data => {
                    const container = document.getElementById('db-status-container');
                    let html = '';
                    const keys = ["all", "deals", "top", "series", "one", "pc"];
                    keys.forEach(key => {
                        const val = data[key] || {};
                        const date = val.date || "Sin Datos";
                        const count = val.count || 0;
                        const type = val.type || "-";
                        const typeClass = type === 'Automática' ? 'auto' : 'manual';
                        const badgeClass = type === 'Automática' ? 'badge-auto' : 'badge-manual';
                        html += `
                            <div class="status-card ${typeClass}">
                                <div><div class="sc-title">${NAMES[key]}</div>
                                <div class="sc-info"><i class="bi bi-clock"></i> ${date} &nbsp;|&nbsp; <i class="bi bi-controller"></i> ${count} Juegos</div></div>
                                <div class="badge-type ${badgeClass}">${type}</div>
                            </div>`;
                    });
                    container.innerHTML = html;
                });
        }

        function updateSlider() {
            const val = document.getElementById('page-slider').value;
            const label = document.getElementById('page-val');
            const warn = document.getElementById('warn-msg');
            if (val == 21) { label.innerText = "TODAS (∞)"; label.classList.add('text-danger'); warn.style.display = 'block'; } 
            else { label.innerText = val; label.classList.remove('text-danger'); warn.style.display = 'none'; }
        }

        function runUpdate() {
            const cat = document.getElementById('cat-select').value;
            let pages = document.getElementById('page-slider').value;
            if (pages == 21) pages = 200; 
            if(!confirm(`¿Iniciar actualización?`)) return;
            document.getElementById('btn-run').disabled = true;
            document.getElementById('progress-container').style.display = 'block';
            document.getElementById('result-area').innerText = "";
            
            fetch(`/api/admin_update?cat=${cat}&pages=${pages}`)
                .then(res => res.json())
                .then(data => {
                    document.getElementById('progress-bar').style.width = "100%";
                    document.getElementById('progress-text').innerText = "¡Completado!";
                    document.getElementById('result-area').innerHTML = `<span class="text-success">Total ${data.total} juegos (Nuevos: ${data.new})</span>`;
                    document.getElementById('btn-run').disabled = false;
                    loadStatus(); stopPolling();
                });
            startPolling();
        }

        let pollInterval;
        function startPolling() {
            pollInterval = setInterval(() => {
                fetch('/api/progress')
                    .then(res => res.json())
                    .then(data => {
                        document.getElementById('progress-bar').style.width = data.percent + "%";
                        document.getElementById('progress-bar').innerText = data.percent + "%";
                        document.getElementById('progress-text').innerText = data.message;
                    });
            }, 1000);
        }
        function stopPolling() { clearInterval(pollInterval); }
    </script>
</body>
</html>
"""

DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Xbox Dashboard</title>
    <link href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.0/dist/css/bootstrap.min.css" rel="stylesheet">
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.0/font/bootstrap-icons.css">
    <style>
        :root { --bg: #121212; --card: #252525; --text: #e0e0e0; --accent: #107c10; --sidebar-text: #e0e0e0; }
        body.light { --bg: #f8f9fa; --card: #ffffff; --text: #212529; --sidebar-text: #333; }
        body { background: var(--bg); color: var(--text); font-family: 'Segoe UI', sans-serif; transition: 0.3s; }
        
        .sidebar { position: fixed; width: 260px; height: 100vh; background: var(--card); border-right: 1px solid #333; padding: 20px; display: flex; flex-direction: column; }
        .main { margin-left: 260px; padding: 30px; }
        
        /* CORRECCIÓN COLOR MENU OSCURO */
        .sidebar, .sidebar label, .sidebar h4, .sidebar small { color: var(--sidebar-text) !important; }
        
        .card-game { background: var(--card); border: 1px solid #444; height: 100%; transition: 0.2s; display: block; text-decoration: none; color: inherit; }
        .card-game:hover { border-color: var(--accent); transform: translateY(-3px); box-shadow: 0 5px 15px rgba(16,124,16,0.3); color: inherit; }
        
        /* AJUSTE IMAGEN COMPLETA */
        .card-game img { 
            height: 177px; 
            width: 100%; 
            object-fit: contain; /* Muestra imagen entera */
            background-color: #000; /* Fondo negro si la imagen no llena el cuadro */
        }
        
        /* AJUSTE TITULO EN NEGRITA */
        .card-title { 
            font-weight: 800 !important; /* Negrita forzada */
            font-size: 1rem;
            margin-bottom: 5px;
            color: inherit;
        }

        .price { color: var(--accent); font-weight: bold; font-size: 1.1rem; }
        
        /* BOTONES DE PAGINACIÓN */
        .btn-page { background: var(--card); color: var(--accent); font-weight: bold; border: 1px solid var(--accent); margin: 0 2px; }
        .btn-page:hover { background: var(--accent); color: white; }
        .btn-page.active { background: var(--accent); color: white; border-color: var(--accent); }

        body.light .sidebar { border-right-color: #ddd; }
        body.light .card-game { border-color: #ddd; }
        body.light .card-game img { background-color: #eee; }

        .filters-container { flex-grow: 1; overflow-y: auto; }
        .bottom-info { margin-top: auto; padding-top: 20px; border-top: 1px solid #444; }
        .header-menu { display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px; }
        .theme-btn { cursor: pointer; font-size: 1.2rem; }
    </style>
</head>
<body>
    <div class="sidebar">
        <div class="header-menu">
            <h4 class="fw-bold m-0" style="color: #107c10 !important;"><i class="bi bi-xbox"></i> <span id="sidebar-title">...</span></h4>
            <i class="bi bi-moon-stars-fill theme-btn" id="theme-icon" title="Cambiar Tema"></i>
        </div>
        
        <a href="/" class="btn btn-outline-secondary w-100 mb-3 btn-sm"><i class="bi bi-arrow-left"></i> Volver al Inicio</a>

        <div class="filters-container">
            
            <div class="mb-3">
                <label class="small fw-bold opacity-75">Buscar:</label>
                <input type="text" id="search-input" class="form-control form-control-sm mt-1" 
                       placeholder="Nombre del juego..." 
                       style="background-color: white; color: black; border-color: #555;">
            </div>

            <div class="mb-3">
                <label class="small fw-bold opacity-75">Juegos por página:</label>
                <select id="items-per-page" class="form-select form-select-sm mt-1" style="background-color: white; color: black; border-color: #555;">
                    <option value="20" selected>20</option>
                    <option value="40">40</option>
                    <option value="60">60</option>
                </select>
            </div>

            <div class="mb-3">
                 <label class="small fw-bold opacity-75">Filtro Precio:</label>
                 <div id="price-filters"></div>
            </div>

            <div class="form-check form-switch mb-3" id="hide-free-container" style="display:none;">
                <input class="form-check-input" type="checkbox" id="hide-free-check">
                <label class="form-check-label small">Ocultar Gratis</label>
            </div>
        </div>

        <div class="bottom-info">
            <small class="d-block opacity-50 text-center">Última actualización:</small>
            <strong id="update-date" class="d-block text-center text-success" style="font-size:0.9rem;">...</strong>
        </div>
    </div>

    <div class="main">
        <div class="d-flex justify-content-between mb-4">
            <h3>Resultados <span class="badge bg-secondary" id="count-badge">0</span></h3>
            <select class="form-select w-auto" id="sort-sel">
                <option value="asc">Precio: Menor a Mayor</option>
                <option value="desc">Precio: Mayor a Menor</option>
            </select>
        </div>

        <div class="row row-cols-2 row-cols-md-5 g-3" id="grid"></div>
        
        <nav class="mt-5">
            <ul class="pagination justify-content-center" id="pagination-controls"></ul>
        </nav>
    </div>

    <script>
        const params = new URLSearchParams(window.location.search);
        const cat = params.get('cat') || 'all';
        let games = [];
        let filteredGames = [];
        let currentPage = 1;
        let itemsPerPage = 20; 
        
        const titles = { 
            'all': 'TODOS', 'deals': 'OFERTAS', 'top': 'TOP PAGOS',
            'series': 'SERIES X|S', 'one': 'XBOX ONE', 'pc': 'PC WINDOWS'
        };
        document.getElementById('sidebar-title').innerText = titles[cat] || 'BIBLIOTECA';

        if (['all', 'series', 'one', 'pc'].includes(cat)) {
            document.getElementById('hide-free-container').style.display = 'block';
        }

        // Lógica de tema persistente
        let isLight = localStorage.getItem('theme') === 'light';
        function applyTheme() {
            document.body.classList.toggle('light', isLight);
            const icon = document.getElementById('theme-icon');
            if(isLight) { icon.classList.replace('bi-moon-stars-fill', 'bi-sun-fill'); }
            else { icon.classList.replace('bi-sun-fill', 'bi-moon-stars-fill'); }
        }
        applyTheme();

        fetch(`/api/data?cat=${cat}`)
            .then(res => res.json())
            .then(data => {
                games = data.games;
                document.getElementById('update-date').innerText = data.date;
                renderFilters();
                render();
            });

        function renderFilters() {
            const ranges = [
                {max:25000, l:"$0 - $25k"}, {max:50000, l:"$25k - $50k"}, 
                {max:75000, l:"$50k - $75k"}, {max:100000, l:"$75k - $100k"}, 
                {max:125000, l:"$100k - $125k"}, {max:150000, l:"$125k - $150k"}, 
                {max:9999999, l:"Más de $150k"}, {max: -1, l: "Todos"}
            ];
            const div = document.getElementById('price-filters');
            div.innerHTML = ranges.map((r,i) => `
                <div class="form-check">
                    <input class="form-check-input" type="radio" name="pf" id="pf${i}" value="${r.max}" ${r.max===-1?'checked':''} onchange="render()">
                    <label class="form-check-label small" for="pf${i}">${r.l}</label>
                </div>
            `).join('');
        }

        function render() {
            const radio = document.querySelector('input[name="pf"]:checked');
            if(!radio) return;
            const maxP = parseFloat(radio.value);
            
            const allRadios = Array.from(document.querySelectorAll('input[name="pf"]'));
            const idx = allRadios.indexOf(radio);
            let minP = 0;
            if (idx > 0 && allRadios[idx-1].value != -1) {
                minP = parseFloat(allRadios[idx-1].value) + 0.01;
            }

            const sort = document.getElementById('sort-sel').value;
            const hideFreeCheck = document.getElementById('hide-free-check');
            const hideFree = hideFreeCheck ? hideFreeCheck.checked : false;
            const searchText = document.getElementById('search-input').value.toLowerCase();
            
            filteredGames = games.filter(g => {
                if (searchText && !g.titulo.toLowerCase().includes(searchText)) return false;
                if (['all', 'series', 'one', 'pc'].includes(cat) && hideFree && g.precio_num === 0) return false;
                if (maxP === -1) return true; 
                if (maxP === 9999999) return g.precio_num > 150000;
                return g.precio_num >= minP && g.precio_num <= maxP;
            });

            filteredGames.sort((a,b) => sort==='asc' ? a.precio_num - b.precio_num : b.precio_num - a.precio_num);
            
            document.getElementById('count-badge').innerText = filteredGames.length;
            renderGrid();
        }

        function renderGrid() {
            const grid = document.getElementById('grid');
            if(filteredGames.length === 0) { 
                grid.innerHTML = "<div class='col-12 text-center text-muted'>Sin resultados.</div>"; 
                document.getElementById('pagination-controls').innerHTML = "";
                return; 
            }
            
            const start = (currentPage - 1) * itemsPerPage;
            const end = start + itemsPerPage;
            const pageGames = filteredGames.slice(start, end);

            grid.innerHTML = pageGames.map(g => `
                <div class="col">
                    <a href="${g.imagen ? g.link : '#'}" target="_blank" class="card card-game">
                        <img src="${g.imagen || ''}" class="card-img-top">
                        <div class="card-body">
                            <div class="card-title">${g.titulo}</div>
                            <div class="price">${g.precio_display}</div>
                        </div>
                    </a>
                </div>
            `).join('');

            renderPagination();
        }

        function renderPagination() {
            const totalPages = Math.ceil(filteredGames.length / itemsPerPage);
            const nav = document.getElementById('pagination-controls');
            if(totalPages <= 1) { nav.innerHTML = ''; return; }

            let html = '';
            html += `<li class="page-item ${currentPage === 1 ? 'disabled' : ''}">
                        <button class="page-link btn-page" onclick="changePage(${currentPage - 1})">«</button>
                     </li>`;

            for(let i = 1; i <= totalPages; i++) {
                if (i === 1 || i === totalPages || (i >= currentPage - 1 && i <= currentPage + 1)) {
                    html += `<li class="page-item">
                                <button class="page-link btn-page ${i === currentPage ? 'active' : ''}" onclick="changePage(${i})">${i}</button>
                             </li>`;
                } else if (i === currentPage - 2 || i === currentPage + 2) {
                     html += `<li class="page-item disabled"><span class="page-link btn-page">...</span></li>`;
                }
            }

            html += `<li class="page-item ${currentPage === totalPages ? 'disabled' : ''}">
                        <button class="page-link btn-page" onclick="changePage(${currentPage + 1})">»</button>
                     </li>`;
            nav.innerHTML = html;
        }

        function changePage(p) {
            if (p < 1) return;
            currentPage = p;
            renderGrid();
            window.scrollTo(0,0);
        }

        document.getElementById('search-input').addEventListener('input', () => { currentPage=1; render(); });
        
        if(document.getElementById('hide-free-check')) {
            document.getElementById('hide-free-check').addEventListener('change', () => { currentPage=1; render(); });
        }
        document.getElementById('sort-sel').addEventListener('change', () => { currentPage=1; render(); });
        
        document.getElementById('items-per-page').addEventListener('change', (e) => {
            itemsPerPage = parseInt(e.target.value);
            currentPage = 1;
            render(); 
        });

        document.getElementById('theme-icon').addEventListener('click', () => {
            isLight = !isLight;
            localStorage.setItem('theme', isLight ? 'light' : 'dark');
            applyTheme();
        });
    </script>
</body>
</html>
"""

# ==========================================
# 3. LOGICA SCRAPER + SCHEDULER
# ==========================================
def run_scraper(category, max_pages, update_type="Manual"):
    global SCAN_STATUS
    SCAN_STATUS['is_running'] = True
    SCAN_STATUS['percent'] = 0
    SCAN_STATUS['message'] = f"Iniciando escaneo {update_type}..."

    url = URLS.get(category, URLS["all"])
    
    options = webdriver.ChromeOptions()
    options.add_argument('--headless=new') 
    options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_argument('--log-level=3')
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    juegos = []

    try:
        driver.get(url)
        time.sleep(3)

        for i in range(max_pages):
            prog = int(((i + 1) / max_pages) * 90)
            SCAN_STATUS['percent'] = prog
            SCAN_STATUS['message'] = f"Página {i+1}/{max_pages}..."

            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(2)
            
            found_btn = False
            try:
                btns = driver.find_elements(By.TAG_NAME, "button")
                for btn in btns:
                    if "cargar más" in btn.text.lower() or "load more" in btn.text.lower():
                        driver.execute_script("arguments[0].click();", btn)
                        time.sleep(3)
                        found_btn = True
                        break
            except: pass
            
            if not found_btn and i > 3:
                SCAN_STATUS['message'] = "Fin de lista detectado."
                break

        SCAN_STATUS['message'] = "Procesando HTML..."
        soup = BeautifulSoup(driver.page_source, 'html.parser')
        prices = soup.find_all(string=re.compile(r'(\$\s?[\d\.,]+|Gratis|Incluido)', re.IGNORECASE))

        for p_node in prices:
            try:
                if len(p_node) > 30: continue
                card = None
                parent = p_node.parent
                for _ in range(7):
                    if parent:
                        parent = parent.parent
                        if parent and parent.find('img'):
                            card = parent; break
                if not card: continue

                title = "Juego Desconocido"
                for tag in ['h3', 'h4', 'span']:
                    for t in card.find_all(tag):
                        txt = t.get_text(strip=True)
                        if len(txt) > 3 and "$" not in txt and "gratis" not in txt.lower():
                            title = txt; break
                    if title != "Juego Desconocido": break
                
                if title == "Juego Desconocido":
                    img = card.find('img')
                    if img and img.get('alt') and "subtítulo" not in img.get('alt').lower():
                        title = img.get('alt')

                img = card.find('img')
                src = img.get('src') or img.get('data-src') or ""

                link = "#"
                a_tag = card.find('a')
                if not a_tag:
                    if card.name == 'a': a_tag = card
                    elif card.parent.name == 'a': a_tag = card.parent
                if a_tag and a_tag.get('href'):
                    link = a_tag.get('href')
                    if not link.startswith('http'): link = "https://www.xbox.com" + link

                p_str = p_node.strip()
                if any(x in p_str.lower() for x in ['gratis','free','incluido']): num = 0.0
                else:
                    try: num = float(re.sub(r'[^\d,]', '', p_str).replace(',', '.'))
                    except: num = 999999.0

                juegos.append({
                    "titulo": title,
                    "precio_display": p_str,
                    "precio_num": num,
                    "imagen": src,
                    "link": link
                })
            except: continue

    except Exception as e: 
        print(e)
        SCAN_STATUS['message'] = f"Error: {str(e)}"
    finally: 
        driver.quit()

    SCAN_STATUS['percent'] = 100
    SCAN_STATUS['message'] = "Guardando..."
    SCAN_STATUS['is_running'] = False
    
    unique = {f"{x['titulo']}{x['precio_num']}": x for x in juegos}.values()
    return list(unique)

# SCHEDULER
def auto_scheduler():
    while True:
        now = datetime.now()
        current_time = now.strftime("%H:%M")
        weekday = str(now.weekday()) # 0=Lunes, 6=Domingo
        
        config = load_scheduler_config()
        
        # Validar si toca ejecutar
        should_run = False
        
        # 1. Validar Hora
        if current_time == config["time"] and now.second < 5:
            # 2. Validar Día de la Semana
            if weekday in config["days"]:
                # 3. Validar Frecuencia (Semanal/Mensual logic es más compleja, por ahora simplificamos a check diario si el dia está habilitado)
                should_run = True
        
        if should_run:
            print(f"⏰ Ejecutando SCHEDULER: {current_time}")
            for cat in config["categories"]:
                print(f" -> Actualizando {cat}...")
                g = run_scraper(cat, 20, "Automática") # 20 paginas por defecto en auto
                update_db(cat, g, "Automática")
            
            time.sleep(61) # Evitar re-ejecución en el mismo minuto
            
        time.sleep(1)

# ==========================================
# 4. RUTAS
# ==========================================

@app.route('/')
def landing(): return render_template_string(HTML_LANDING)

@app.route('/login', methods=['GET', 'POST'])
@app.route('/admin', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        if request.form.get('username') == ADMIN_USER and request.form.get('password') == ADMIN_PASS:
            session['logged_in'] = True
            return redirect('/admin/panel')
        else: return render_template_string(HTML_LOGIN, error="Credenciales incorrectas")
    return render_template_string(HTML_LOGIN, error=None)

@app.route('/admin/panel')
def admin_panel():
    if not session.get('logged_in'): return redirect('/login')
    return render_template_string(HTML_ADMIN)

@app.route('/dashboard')
def dashboard(): return render_template_string(DASHBOARD_HTML)

# API
@app.route('/local-img/<path:filename>')
def custom_static(filename):
    return send_from_directory('.', filename)

@app.route('/api/data')
def get_data():
    cat = request.args.get('cat', 'all')
    db = load_db()
    return jsonify(db.get(cat, {"games": [], "date": "Error"}))

@app.route('/api/db_status')
def get_status():
    db = load_db()
    return jsonify(db)

@app.route('/api/admin_update')
def api_update():
    if not session.get('logged_in'): return jsonify({"error": "Unauthorized"}), 403
    cat = request.args.get('cat')
    pages = int(request.args.get('pages', 5))
    
    games = run_scraper(cat, pages, "Manual")
    total, new_count = update_db(cat, games, "Manual")
    
    return jsonify({"status": "ok", "total": total, "new": new_count})

@app.route('/api/progress')
def api_progress():
    return jsonify(SCAN_STATUS)

@app.route('/api/scheduler_config')
def get_scheduler_config():
    return jsonify(load_scheduler_config())

@app.route('/api/save_scheduler', methods=['POST'])
def api_save_scheduler():
    if not session.get('logged_in'): return jsonify({"error": "Unauthorized"}), 403
    config = request.json
    save_scheduler_config(config)
    return jsonify({"status": "ok"})

def open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:5000")

if __name__ == '__main__':
    threading.Thread(target=open_browser).start()
    threading.Thread(target=auto_scheduler, daemon=True).start()
    app.run(debug=True, port=5000, use_reloader=False)