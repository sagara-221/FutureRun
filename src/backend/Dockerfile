FROM python:3.11-slim

WORKDIR /app

# システムパッケージの更新とFFmpeg、フォントのインストール
RUN apt-get update && apt-get install -y \
    ffmpeg \
    fonts-noto-cjk \
    fonts-liberation \
    fontconfig \
    && rm -rf /var/lib/apt/lists/*

# フォントキャッシュを更新
RUN fc-cache -fv

# 依存をコピーしてインストール
COPY src/backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# アプリケーションコードをコピー
COPY src/backend/ /app

# credentialsディレクトリを作成
RUN mkdir -p /app/credentials

# Cloud Run環境であることを示すフラグ（メタデータサーバー認証を使用）
ENV DOCKER_ENV=true
ENV K_SERVICE=future-run

# Cloud Run が指定する PORT を使用
ENV PORT=8080

# 起動
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
