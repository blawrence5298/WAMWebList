import os
import sys
from flask import Flask, request, jsonify, send_file, Response
import threading
import webbrowser
import time
from Utilities.auto_export import run_auto_export, run_serial_scraper

app = Flask(__name__)

if getattr(sys, 'frozen', False):
    # Running in a PyInstaller bundle
    BASE_DIR = sys._MEIPASS
    EXE_DIR = os.path.dirname(sys.executable)
else:
    # Running in normal Python environment
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))
    EXE_DIR = BASE_DIR

@app.route('/')
def index():
    # Serve the main app with cache disabling headers
    response = send_file(os.path.join(BASE_DIR, 'wam_app.html'))
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

@app.route('/api/export', methods=['POST'])
def auto_export_endpoint():
    try:
        result = run_auto_export(EXE_DIR)
        if result.get("success"):
            return jsonify({
                "success": True,
                "routebook_path": result["routebook"],
                "inspection_path": result["inspection_history"]
            })
        else:
            return jsonify({"success": False, "error": result.get("error", "Unknown error")}), 500
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/serial_numbers', methods=['POST'])
def serial_numbers_endpoint():
    data = request.json
    target_accounts = data.get('accounts', [])
    if not target_accounts:
        return jsonify({"success": False, "error": "No accounts provided"}), 400
    
    return Response(run_serial_scraper(EXE_DIR, target_accounts), mimetype='application/x-ndjson')

@app.route('/api/download')
def download_file():
    filepath = request.args.get('path')
    if not filepath or not os.path.exists(filepath):
        return "File not found", 404
    # Ensure filepath is within downloads for security
    download_dir = os.path.join(EXE_DIR, "downloads")
    if not os.path.abspath(filepath).startswith(os.path.abspath(download_dir)):
        return "Unauthorized", 403
    return send_file(filepath, as_attachment=True)

def start_server(port=5000):
    # Disable reloader to prevent duplicate processes
    app.run(host='127.0.0.1', port=port, debug=True, use_reloader=False)

def open_browser(port=5000):
    time.sleep(1.5)
    webbrowser.open(f"http://127.0.0.1:{port}/")

if __name__ == '__main__':
    # Only open browser in the main process, not the reloader (though reloader is disabled now)
    if not os.environ.get("WERKZEUG_RUN_MAIN"):
        threading.Thread(target=open_browser, daemon=True).start()
    start_server()
