FROM nvidia/cuda:12.1.1-cudnn8-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.11 python3-pip python3.11-venv \
    curl git \
    texlive-full latexmk \
    && rm -rf /var/lib/apt/lists/*

# uv for faster installs
RUN pip3 install --no-cache-dir uv

# GPU ML stack
RUN uv pip install --system \
    torch==2.2.2+cu121 torchvision torchaudio \
    --extra-index-url https://download.pytorch.org/whl/cu121

# General ML + tooling
RUN uv pip install --system \
    numpy pandas scikit-learn matplotlib seaborn \
    scipy statsmodels xgboost lightgbm \
    transformers datasets accelerate peft \
    jupyter nbconvert \
    litellm

WORKDIR /workspace

ENTRYPOINT ["python3"]
