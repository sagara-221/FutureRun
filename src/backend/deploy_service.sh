#!/bin/bash
set -e

# 設定
export PROJECT_ID=**
export REGION=**
export REPO=**
export IMAGE=**
export TAG=latest

echo "=== Cloud Run デプロイ開始 ==="

# プロジェクト設定
gcloud config set project $PROJECT_ID

# .envファイルから環境変数を読み込み（現在のディレクトリから）
if [ -f .env ]; then
  source .env
  echo "✓ 環境変数を .env ファイルから読み込みました"
else
  echo "❌ エラー: .env ファイルが見つかりません"
  exit 1
fi

# 環境変数の構築
ENV_VARS="GCS_BUCKET_NAME=${GCS_BUCKET_NAME}"
ENV_VARS="${ENV_VARS},RACE_MASTER_PATH=${RACE_MASTER_PATH}"
ENV_VARS="${ENV_VARS},IMPORTANT_POINTS_PATH=${IMPORTANT_POINTS_PATH}"
ENV_VARS="${ENV_VARS},COMPLETE_VIDEO_PATH=${COMPLETE_VIDEO_PATH}"
ENV_VARS="${ENV_VARS},COMPLETE_VIDEO_URL=${COMPLETE_VIDEO_URL}"
ENV_VARS="${ENV_VARS},VIDEO_NUM=${VIDEO_NUM}"
ENV_VARS="${ENV_VARS},GCP_PROJECT_ID=${GCP_PROJECT_ID}"
ENV_VARS="${ENV_VARS},GCP_LOCATION=${GCP_LOCATION}"
ENV_VARS="${ENV_VARS},GOOGLE_CLOUD_PROJECT=${GOOGLE_CLOUD_PROJECT}"
ENV_VARS="${ENV_VARS},VEO3_CONFIG_PATH=${VEO3_CONFIG_PATH}"
ENV_VARS="${ENV_VARS},RAW_VIDEO_PATH=${RAW_VIDEO_PATH}"
ENV_VARS="${ENV_VARS},VEO3_API_BASE_URL=${VEO3_API_BASE_URL}"
ENV_VARS="${ENV_VARS},VEO3_API_VERSION=${VEO3_API_VERSION}"
ENV_VARS="${ENV_VARS},VEO3_PREDICT_LONG_RUNNING_ENDPOINT=${VEO3_PREDICT_LONG_RUNNING_ENDPOINT}"
ENV_VARS="${ENV_VARS},VEO3_FETCH_PREDICT_ENDPOINT=${VEO3_FETCH_PREDICT_ENDPOINT}"
ENV_VARS="${ENV_VARS},VEO3_ENDPOINT_PATTERN=${VEO3_ENDPOINT_PATTERN}"
ENV_VARS="${ENV_VARS},API_CONTENT_TYPE=${API_CONTENT_TYPE}"
ENV_VARS="${ENV_VARS},OPENWEATHER_API_KEY=${OPENWEATHER_API_KEY}"

echo "✓ 環境変数を構築しました"

# Dockerイメージのビルド（プロジェクトルートから実行）
echo "=== Dockerイメージをビルド中 ==="
cd ../../  # プロジェクトルートに移動
docker build --platform linux/amd64 -f src/backend/Dockerfile -t ${IMAGE}:${TAG} .

# イメージのタグ付け
echo "=== イメージをタグ付け中 ==="
docker tag ${IMAGE}:${TAG} ${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${IMAGE}:${TAG}

# Docker認証
echo "=== Docker認証を設定中 ==="
gcloud auth configure-docker ${REGION}-docker.pkg.dev --quiet

# イメージのプッシュ
echo "=== イメージをプッシュ中 ==="
docker push ${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${IMAGE}:${TAG}

# Cloud Runにデプロイ
echo "=== Cloud Runにデプロイ中 ==="
gcloud run deploy future-run \
  --image ${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/${IMAGE}:${TAG} \
  --platform managed \
  --region asia-northeast1 \
  --allow-unauthenticated \
  --port 8080 \
  --memory 1Gi \
  --cpu 1 \
  --timeout 3600 \
  --min-instances 0 \
  --max-instances 1 \
  --set-env-vars "${ENV_VARS}"

# サービスURLを取得
SERVICE_URL=$(gcloud run services describe future-run \
  --platform managed \
  --region asia-northeast1 \
  --format 'value(status.url)')

echo "=== デプロイ完了 ==="
echo "サービスURL: ${SERVICE_URL}"
echo "APIテスト: curl ${SERVICE_URL}"
