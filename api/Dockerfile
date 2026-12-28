FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libegl1 libgles2 curl \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
ENV PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt requirements-processamento.txt ./
RUN pip install --no-cache-dir -r requirements-processamento.txt
# Detector de pose e silhueta (MediaPipe, Apache-2.0)
RUN mkdir -p /opt/models && curl -fsSL -o /opt/models/pose_landmarker_heavy.task \
    https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task
RUN useradd -m virfi && mkdir /data && chown virfi /data
# Compila e guarda em cache o modelo de corpo. Vem antes do resto do código para que
# mudanças no app não regravem esta camada de ~1,2 GB.
COPY app/__init__.py ./app/
COPY app/body/__init__.py app/body/model.py ./app/body/
USER virfi
RUN python -c "from app.body.model import get_body; get_body('female'); get_body('male')"
COPY app ./app
COPY pesos ./pesos
COPY tests ./tests
