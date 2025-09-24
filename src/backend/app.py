from fastapi import FastAPI, HTTPException, Form, File, UploadFile
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import json
import os
from os import environ
from dotenv import load_dotenv
import logging
import uuid
import re
from typing import Optional
from utils import validate_job_id, get_gcs_client_and_bucket, handle_server_error


load_dotenv()


GCS_BUCKET_NAME = environ.get("GCS_BUCKET_NAME", "")
RACE_MASTER_PATH = environ.get("RACE_MASTER_PATH", "")
IMPORTANT_POINTS_PATH = environ.get("IMPORTANT_POINTS_PATH", "")
COMPLETE_VIDEO_PATH = environ.get("COMPLETE_VIDEO_PATH", "")
COMPLETE_VIDEO_URL = environ.get("COMPLETE_VIDEO_URL", "")
VIDEO_NUM = int(environ.get("VIDEO_NUM", 5))

# ログ設定
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Future Run API")

# CORS対策のミドルウェアを追加
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # フルアクセス許可
    allow_credentials=True,
    allow_methods=["*"],  # 全てのHTTPメソッドを許可
    allow_headers=["*"],  # 全てのヘッダーを許可
)


def _calculate_estimated_passage_time(
    kilometer: float, target_finish_time: str, start_time: str = "09:00:00"
) -> str:
    """
    目標完走時間と距離から通過予定時刻を計算する

    Args:
        kilometer (float): コース上の位置（キロメートル）
        target_finish_time (str): 目標完走時間 (HH:MM:SS形式)
        start_time (str): 大会開始時刻 (HH:MM:SS形式)

    Returns:
        str: 通過予定時刻 (HH:MM:SS形式)
    """
    try:
        # 目標完走時間を分に変換
        target_hours, target_minutes, target_seconds = map(
            int, target_finish_time.split(":")
        )
        target_total_minutes = target_hours * 60 + target_minutes + target_seconds / 60

        # その地点の通過予定時刻を計算（距離比例）
        passage_time_minutes = (kilometer / 42.195) * target_total_minutes
        passage_hours = int(passage_time_minutes // 60)
        passage_minutes = int(passage_time_minutes % 60)
        passage_seconds = int((passage_time_minutes % 1) * 60)

        # 大会開始時刻に通過時間を加算
        start_hour, start_minute, start_second = map(int, start_time.split(":"))

        total_seconds = (
            start_hour * 3600
            + start_minute * 60
            + start_second
            + passage_hours * 3600
            + passage_minutes * 60
            + passage_seconds
        )

        final_hour = (total_seconds // 3600) % 24
        final_minute = (total_seconds % 3600) // 60
        final_second = total_seconds % 60

        return f"{final_hour:02d}:{final_minute:02d}:{final_second:02d}"

    except Exception as e:
        logger.warning(f"通過予定時刻計算エラー: kilometer={kilometer}, error={e}")
        return "00:00:00"


def _submit_cloud_run_job(
    job_id: str,
    race_id: str,
    target_pace: str,
    past_experience: str = None,
    video_purpose: str = None,
) -> None:
    """Cloud Run Jobsにジョブを直接投入"""
    logger.info("=== Cloud Run Jobs ジョブ投入開始 ===")
    logger.info(f"ジョブパラメータ: job_id={job_id}, race_id={race_id}, target_pace={target_pace}")
    
    try:
        from google.cloud import run_v2
        
        project_id = os.getenv("GCP_PROJECT_ID", "future-run")
        region = os.getenv("GCP_LOCATION", "us-central1")
        job_name = "future-run-job"
        
        logger.info(f"Cloud Run Jobs設定: project_id={project_id}, region={region}, job_name={job_name}")

        # 実行引数を構築
        args = [
            f"--job-type=full_analysis",
            f"--job-id={job_id}",
            f"--race-id={race_id}",
            f"--target-time={target_pace}",
        ]

        if past_experience:
            args.append(f"--race-experience={past_experience}")
        if video_purpose:
            args.append(f"--video-purpose={video_purpose}")

        logger.info(f"実行引数: {args}")

        # Cloud Run Jobs クライアントを作成
        client = run_v2.JobsClient()
        job_path = f"projects/{project_id}/locations/{region}/jobs/{job_name}"
        
        # RunJobRequestを正しい構造で作成（overridesを使用）
        request = run_v2.RunJobRequest(
            name=job_path,
            overrides=run_v2.RunJobRequest.Overrides(
                container_overrides=[
                    run_v2.RunJobRequest.Overrides.ContainerOverride(
                        args=args
                    )
                ]
            )
        )

        logger.info("🚀 Cloud Run Jobs実行開始...")

        # ジョブを実行
        operation = client.run_job(request=request)
        
        logger.info(f"🚀 Cloud Run Job 実行開始: operation_name={operation.operation.name}")
        logger.info("=== Cloud Run Jobs ジョブ投入完了 ===")

    except Exception as e:
        logger.error(f"❌ Cloud Run Jobs実行でエラー: {e}")
        raise


# ヘルスチェック用エンドポイント
@app.get("/")
async def health_check():
    return {"message": "Hello Future Run"}


# 01_大会一覧取得API
@app.get("/api/races")
async def get_races():
    """GCSから大会マスターデータを読み込み、大会一覧情報を返却するAPI。"""
    try:
        logger.debug("Fetching race master data from GCS...")
        _, bucket = get_gcs_client_and_bucket()
        blob = bucket.blob(RACE_MASTER_PATH)
        content = blob.download_as_text(encoding="utf-8")
        data = json.loads(content)
        logger.debug("GCS data fetched successfully.")
        races = [
            {
                "race_id": key,
                "name": value.get("race_name", ""),
                "date": value.get("race_date", ""),
                "description": value.get("description", ""),
                "gpx_url": value.get("gpx_url", "")
            }
            for key, value in data.items()
        ]
        return JSONResponse(status_code=200, content={"races": races})
    except FileNotFoundError:
        logger.exception("Race master file not found: %s", RACE_MASTER_PATH)
        raise HTTPException(status_code=500, detail="大会データの取得に失敗しました")
    except Exception:
        return handle_server_error("get_races")


# 02_重要地点解析・動画生成・動画編集一括実行API
@app.post("/api/generate-plan")
async def generate_plan(
    race_id: str = Form(...),
    target_pace: str = Form(...),
    past_experience: Optional[str] = Form(None),
    video_purpose: Optional[str] = Form(None),
    running_data: Optional[UploadFile] = File(None),
):
    """重要地点解析・動画生成・動画編集を一括実行し、ジョブUUIDを発行するAPI。"""
    try:
        logger.debug("Starting full analysis for race_id: %s, target_pace: %s", race_id, target_pace)

        # 必須パラメータのバリデーション
        if not race_id:
            return JSONResponse(
                status_code=400,
                content={"error": "必須パラメータが不足しています: race_id"},
            )

        if not target_pace:
            return JSONResponse(
                status_code=400,
                content={"error": "必須パラメータが不足しています: target_pace"},
            )

        # 目標ペースの形式チェック（HH:MM:SS）
        pace_pattern = r"^([0-9]{1,2}):([0-5][0-9]):([0-5][0-9])$"
        if not re.match(pace_pattern, target_pace):
            return JSONResponse(
                status_code=400, content={"error": "目標ペースの形式が不正です"}
            )

        # 大会IDの存在確認
        _, bucket = get_gcs_client_and_bucket()
        race_master_blob = bucket.blob(RACE_MASTER_PATH)

        try:
            race_master_content = race_master_blob.download_as_text(encoding="utf-8")
            race_master_data = json.loads(race_master_content)

            if race_id not in race_master_data:
                return JSONResponse(
                    status_code=400, content={"error": "指定された大会IDが存在しません"}
                )
        except Exception:
            logger.exception("Failed to validate race_id: %s", race_id)
            return JSONResponse(
                status_code=500, content={"error": "大会データの確認に失敗しました"}
            )

        # ジョブUUID生成
        job_id = str(uuid.uuid4())
        logger.info("Generated job_id: %s for race_id: %s", job_id, race_id)

        # トレーニングデータのアップロード処理
        if running_data:
            logger.debug("Training data file uploaded: %s", running_data.filename)
            blob = bucket.blob(f"data/{job_id}/training_data.csv")
            blob.upload_from_file(
                running_data.file, content_type=running_data.content_type
            )
            logger.info("Uploaded training data to GCS: %s", blob.public_url)

        # Cloud Run Jobsに直接ジョブを投入
        logger.info("� Cloud Run Jobsに直接ジョブを投入: job_id=%s", job_id)
        _submit_cloud_run_job(
            job_id=job_id,
            race_id=race_id,
            target_pace=target_pace,
            past_experience=past_experience,
            video_purpose=video_purpose,
        )

        logger.info("✅ ジョブ投入完了、UUIDを返却: job_id=%s", job_id)
        return JSONResponse(status_code=200, content={"job_id": job_id})

    except Exception:
        return handle_server_error("generate_plan")


# 03_重要地点情報取得可否確認API
@app.get("/api/jobs/{job_id}/important-points/status")
async def get_important_points_status(job_id: str):
    """重要地点解析の進捗状況を確認するAPI。"""
    try:
        # UUIDバリデーション
        error_response = validate_job_id(job_id)
        if error_response:
            return error_response

        logger.debug("Checking important points status for job_id: %s", job_id)
        _, bucket = get_gcs_client_and_bucket()

        # AIによる重要地点判定結果存在確認
        important_points_path = IMPORTANT_POINTS_PATH.format(job_id=job_id)
        blob = bucket.blob(important_points_path)

        if blob.exists():
            logger.debug("Important points file exists for job_id: %s", job_id)
            return JSONResponse(status_code=200, content={"status": "completed"})
        else:
            logger.debug("Important points file not found for job_id: %s", job_id)
            return JSONResponse(status_code=200, content={"status": "processing"})
    except Exception:
        return handle_server_error("get_important_points_status", job_id)


# 04_重要地点情報取得API
@app.get("/api/jobs/{job_id}/important-points")
async def get_important_points(job_id: str):
    """重要地点の詳細情報（気象・アドバイス等）を取得するAPI。"""
    try:
        # UUIDバリデーション
        error_response = validate_job_id(job_id)
        if error_response:
            return error_response

        logger.debug("Getting important points for job_id: %s", job_id)
        _, bucket = get_gcs_client_and_bucket()

        # 重要地点解析結果ファイルの取得
        important_points_path = IMPORTANT_POINTS_PATH.format(job_id=job_id)
        blob = bucket.blob(important_points_path)

        if not blob.exists():
            logger.warning("Important points file not found for job_id: %s", job_id)
            return JSONResponse(
                status_code=404,
                content={
                    "status": "error",
                    "message": "指定されたジョブIDが見つかりません",
                },
            )

        # JSON形式の解析結果を取得・パース
        content = blob.download_as_text(encoding="utf-8")
        raw_data = json.loads(content)

        # 目標完走時間を取得（デフォルト値設定）
        target_finish_time = raw_data.get("target_finish_time", "04:00:00")

        # API仕様書に合わせて配列形式に変換
        important_points_list = []
        if "important_points" in raw_data:
            important_points_data = raw_data["important_points"]

            # リスト形式のデータを処理
            for point_data in important_points_data:
                kilometer = point_data.get("kilometer", None)
                temperature = point_data.get("temperature", None)
                humidity = point_data.get("humidity", None)
                
                # 通過予定時刻を計算
                estimated_passage_time = _calculate_estimated_passage_time(
                    kilometer, target_finish_time
                )
                
                # 天気状況は実際のデータから取得（デフォルト値も設定）
                weather_condition = point_data.get("weather_condition", None)
                
                formatted_point = {
                    "point_id": point_data.get("point_id"),
                    "kilometer": kilometer,
                    "location": point_data.get("location")
                    or point_data.get("point_name"),
                    "estimated_passage_time": estimated_passage_time,
                    "temperature": temperature,
                    "apparent_temperature": point_data.get("apparent_temperature"),
                    "humidity": humidity,
                    "wind_strength": point_data.get("wind_strength"),
                    "wind_direction": point_data.get("wind_direction"),
                    "weather_condition": weather_condition,
                    "surroundings": point_data.get("surroundings"),
                    "advice": point_data.get("advice"),
                }
                important_points_list.append(formatted_point)

        logger.debug(
            "Successfully retrieved important points data for job_id: %s", job_id
        )
        return JSONResponse(
            status_code=200,
            content={"status": "success", "data": important_points_list},
        )
    except Exception:
        return handle_server_error("get_important_points", job_id)


# 05_動画生成状態確認API
@app.get("/api/jobs/{job_id}/video-status")
async def get_video_status(job_id: str):
    """動画生成の進捗状況を確認するAPI。"""
    try:
        # UUIDバリデーション
        error_response = validate_job_id(job_id)
        if error_response:
            return error_response

        _, bucket = get_gcs_client_and_bucket()

        # 重要地点解析結果ファイルの取得
        important_points_path = IMPORTANT_POINTS_PATH.format(job_id=job_id)
        blob = bucket.blob(important_points_path)

        if not blob.exists():
            logger.warning("Important points file not found for job_id: %s", job_id)
            return JSONResponse(
                status_code=404,
                content={
                    "status": "error",
                    "message": "指定されたジョブIDが見つかりません",
                },
            )

        # JSON形式の解析結果を取得・パース
        content = blob.download_as_text(encoding="utf-8")
        raw_data = json.loads(content)

        # important_pointsからpoint_idのリストを取得
        important_points_data = raw_data.get("important_points", [])
        video_ids = [
            point.get("point_id")
            for point in important_points_data
            if point.get("point_id")
        ]

        logger.debug("Checking video status for job_id: %s", job_id)

        # 5つの重要地点の動画ファイル存在確認
        video_files_exist = True
        for point_id in video_ids:
            video_path = COMPLETE_VIDEO_PATH.format(job_id=job_id, point_id=point_id)
            blob = bucket.blob(video_path)
            if not blob.exists():
                logger.debug("Video file not found: %s", video_path)
                video_files_exist = False
                break
        if video_files_exist:
            logger.debug("All video files exist for job_id: %s", job_id)
            return JSONResponse(status_code=200, content={"status": "completed"})
        else:
            logger.debug("Not all video files exist for job_id: %s", job_id)
            return JSONResponse(status_code=200, content={"status": "processing"})

    except HTTPException:
        raise
    except Exception:
        return handle_server_error("get_video_status", job_id)


# 06_動画取得API
@app.get("/api/jobs/{job_id}/video")
async def get_video(job_id: str):
    """完成した動画のURLの一覧を取得するAPI。"""
    try:
        # UUIDバリデーション
        error_response = validate_job_id(job_id)
        if error_response:
            return error_response

        logger.debug("Getting video URLs for job_id: %s", job_id)
        _, bucket = get_gcs_client_and_bucket()

        # 重要地点解析結果ファイルの取得
        important_points_path = IMPORTANT_POINTS_PATH.format(job_id=job_id)
        blob = bucket.blob(important_points_path)

        if not blob.exists():
            logger.warning("Important points file not found for job_id: %s", job_id)
            return JSONResponse(
                status_code=404,
                content={
                    "status": "error",
                    "message": "指定されたジョブIDが見つかりません",
                },
            )

        # JSON形式の解析結果を取得・パース
        content = blob.download_as_text(encoding="utf-8")
        raw_data = json.loads(content)

        if "important_points" not in raw_data:
            logger.warning(
                "important_points not found in important points data for job_id: %s",
                job_id,
            )
            return JSONResponse(
                status_code=404,
                content={
                    "status": "error",
                    "message": "重要地点データが見つかりません",
                },
            )

        # 動画URLリストを作成
        video_urls = []
        important_points_data = raw_data["important_points"]

        # リスト形式のデータからpoint_idを取得
        point_ids = [
            point.get("point_id")
            for point in important_points_data
            if point.get("point_id")
        ]

        for point_id in point_ids:
            video_path = COMPLETE_VIDEO_PATH.format(job_id=job_id, point_id=point_id)
            video_blob = bucket.blob(video_path)

            if video_blob.exists():
                video_url = COMPLETE_VIDEO_URL.format(
                    BUCKET_NAME=GCS_BUCKET_NAME, job_id=job_id, point_id=point_id
                )
                video_urls.append({"point_id": point_id, "video_url": video_url})
            else:
                logger.warning("Video file not found: %s", video_path)

        # 動画が1つも見つからない場合
        if not video_urls:
            logger.warning("No video files found for job_id: %s", job_id)
            return JSONResponse(
                status_code=404,
                content={"status": "error", "message": "動画ファイルが見つかりません"},
            )

        logger.debug(
            "Successfully retrieved %d video URLs for job_id: %s",
            len(video_urls),
            job_id,
        )
        return JSONResponse(
            status_code=200, content={"status": "success", "data": video_urls}
        )

    except HTTPException:
        raise
    except Exception:
        return handle_server_error("get_video", job_id)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8080)
