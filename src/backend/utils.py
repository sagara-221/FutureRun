"""
ユーティリティ関数モジュール
"""

import logging
import uuid
import json
import os
from typing import Optional
from fastapi.responses import JSONResponse
from google.cloud import storage

# ログ設定
logger = logging.getLogger(__name__)


def validate_job_id(job_id: str) -> Optional[JSONResponse]:
    """ジョブIDのUUID形式をバリデーションし、エラー時はJSONResponseを返す"""
    try:
        uuid.UUID(job_id)
        return None
    except ValueError:
        logger.warning("Invalid UUID format: %s", job_id)
        return JSONResponse(
            status_code=400,
            content={"status": "error", "message": "無効なジョブID形式です"},
        )


def get_gcs_client_and_bucket():
    """GCSクライアントとバケットを取得"""
    from os import environ

    GCS_BUCKET_NAME = environ["GCS_BUCKET_NAME"]
    client = storage.Client()
    bucket = client.bucket(GCS_BUCKET_NAME)
    return client, bucket


def handle_server_error(operation: str, job_id: str = None) -> JSONResponse:
    """サーバーエラーの共通ハンドリング"""
    error_msg = f"Unexpected error in {operation}"
    if job_id:
        error_msg += f" for job_id: {job_id}"
    logger.exception(error_msg)
    return JSONResponse(
        status_code=500,
        content={"status": "error", "message": "内部サーバーエラーが発生しました"},
    )


def load_llm_settings():
    """LLM設定ファイルを読み込む"""
    config_path = os.path.join(os.path.dirname(__file__), "conf", "llm_config.json")
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)
