#!/bin/bash

# Cloud Run Jobs用デプロイスクリプト

set -e

# 設定変数
PROJECT_ID=**
REGION=**
JOB_NAME=**
IMAGE_NAME=**

echo "=== Cloud Run Jobs デプロイスクリプト ==="
echo "プロジェクト: ${PROJECT_ID}"
echo "リージョン: ${REGION}"
echo "ジョブ名: ${JOB_NAME}"
echo "イメージ: ${IMAGE_NAME}"

# .envファイルから環境変数を読み込み
if [ -f ".env" ]; then
    echo "環境変数を.envファイルから読み込み中..."
    export $(grep -v '^#' .env | xargs)
    echo "環境変数読み込み完了"
else
    echo "警告: .envファイルが見つかりません"
fi

# Google Cloud認証確認
echo "Google Cloud認証確認中..."
if ! gcloud auth list --filter=status:ACTIVE --format="value(account)" | grep -q "."; then
    echo "エラー: Google Cloudにログインしていません"
    echo "以下のコマンドを実行してください:"
    echo "gcloud auth login"
    exit 1
fi

# プロジェクト設定
gcloud config set project ${PROJECT_ID}

# Container Registry API有効化
echo "Container Registry API有効化中..."
gcloud services enable containerregistry.googleapis.com
gcloud services enable cloudbuild.googleapis.com
gcloud services enable run.googleapis.com

# Docker イメージのビルドとプッシュ
echo "Docker イメージをビルド中..."
docker build --platform linux/amd64 -f Dockerfile.job -t ${IMAGE_NAME} .

echo "Docker イメージをプッシュ中..."
docker push ${IMAGE_NAME}

# Cloud Run Jobの作成/更新
echo "Cloud Run Job をデプロイ中..."

# 環境変数の設定
ENV_VARS=""
if [ -f ".env" ]; then
    while IFS= read -r line; do
        # コメント行と空行をスキップ
        if [[ $line =~ ^[[:space:]]*# ]] || [[ -z "$line" ]]; then
            continue
        fi
        
        # キー=値の形式をチェック
        if [[ $line =~ ^[^=]+=[^=]*$ ]]; then
            if [ -z "$ENV_VARS" ]; then
                ENV_VARS="$line"
            else
                ENV_VARS="$ENV_VARS,$line"
            fi
        fi
    done < .env
fi

# Cloud Run Jobのデプロイ
# 環境変数の準備
ENV_ARGS=""
if [ -n "$ENV_VARS" ]; then
    IFS=',' read -ra VARS <<< "$ENV_VARS"
    for var in "${VARS[@]}"; do
        IFS='=' read -ra KV <<< "$var"
        if [ -n "${KV[0]}" ]; then
            ENV_ARGS="${ENV_ARGS} --set-env-vars=${KV[0]}=${KV[1]}"
        fi
    done
fi

# 既存のジョブが存在するかチェック
if gcloud run jobs describe ${JOB_NAME} --region=${REGION} >/dev/null 2>&1; then
    echo "既存のジョブを更新中..."
    gcloud run jobs update ${JOB_NAME} \
        --image=${IMAGE_NAME} \
        --region=${REGION} \
        --cpu=2 \
        --memory=4Gi \
        --max-retries=3 \
        --task-timeout=3600 \
        --parallelism=1 \
        ${ENV_ARGS}
else
    echo "新しいジョブを作成中..."
    gcloud run jobs create ${JOB_NAME} \
        --image=${IMAGE_NAME} \
        --region=${REGION} \
        --cpu=2 \
        --memory=4Gi \
        --max-retries=3 \
        --task-timeout=3600 \
        --parallelism=1 \
        ${ENV_ARGS}
fi

echo "=== デプロイ完了 ==="
echo "Cloud Run Job: ${JOB_NAME}"
echo "イメージ: ${IMAGE_NAME}"
echo ""
echo "ジョブ実行方法:"
echo "gcloud run jobs execute ${JOB_NAME} --region=${REGION} --args='--job-type=video_generation,--job-id=YOUR_JOB_ID'"
echo ""
echo "ジョブ一覧確認:"
echo "gcloud run jobs list --region=${REGION}"
echo ""
echo "ジョブ実行履歴:"
echo "gcloud run jobs executions list --job=${JOB_NAME} --region=${REGION}"
