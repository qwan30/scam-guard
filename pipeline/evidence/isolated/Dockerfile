FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c AS base
RUN apt-get update && apt-get install --no-install-recommends -y python3-pil tesseract-ocr tesseract-ocr-vie tesseract-ocr-eng zbar-tools && rm -rf /var/lib/apt/lists/*
FROM base AS fixtures
RUN apt-get update && apt-get install --no-install-recommends -y fonts-dejavu-core qrencode
COPY fixtures.py /fixtures.py
ENTRYPOINT ["python3","-I","/fixtures.py"]
FROM base
ENV OMP_THREAD_LIMIT=1
COPY decode.py /decode.py
USER 65534:65534
ENTRYPOINT ["python3","-I","-B","/decode.py"]
