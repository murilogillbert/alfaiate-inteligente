from flask import Flask
import subprocess
import time

app = Flask(__name__)

@app.route('/')
def home():
    return "🚀 Servidor Flask com ngrok (HTTPS) ativo via domínio fixo!"

@app.route('/status')
def status():
    return {"status": "ok", "secure": True}

if __name__ == '__main__':
    # Inicia ngrok com domínio personalizado
    subprocess.Popen(["ngrok", "http", "--domain=virfi.ngrok.app", "5000"])
    
    time.sleep(2)

    app.run(host='0.0.0.0', port=5000)
