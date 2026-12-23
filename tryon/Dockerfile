FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cu126
# DWPose roda em CPU (onnxruntime), poupando VRAM. fashn-human-parser NÃO é instalado.
RUN pip install --no-cache-dir onnxruntime safetensors huggingface_hub pillow numpy opencv-python-headless \
    tqdm einops matplotlib sqlalchemy "psycopg[binary]" fastapi python-multipart itsdangerous
RUN pip install --no-cache-dir --no-deps \
    https://codeload.github.com/fashn-AI/fashn-vton-1.5/tar.gz/194a30deb69ebf9acc445a13a8695a0d85aa16ea
COPY tryon/fashn_human_parser ./fashn_human_parser
COPY tryon/worker.py .
COPY api/app ./app
ENV PYTHONUNBUFFERED=1
RUN useradd -m virfi && mkdir /data && chown virfi /data
USER virfi
CMD ["python", "worker.py"]
