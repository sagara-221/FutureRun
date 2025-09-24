"""
07_重要地点解析処理機能
- 大会情報、気象情報、個人データをもとにVertex AI Geminiを利用してユーザーにとっての重要地点を5箇所選定
- 各重要地点での走り方アドバイスと動画生成用プロンプトを生成
- 解析結果をCloud Storageに保存
"""

import google.generativeai as genai
import json
import os
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Optional, List
import uuid

from utils import load_llm_settings, get_gcs_client_and_bucket
from training_analysis import analyze_training_data_from_csv
from weather_forecast import get_weather_forecast_data
from create_video import VideoGenerator
from video_editor import VideoEditor

logger = logging.getLogger(__name__)


def analyze_important_points(
    job_id: str,
    race_id: str,
    target_finish_time: str,
    race_experience: Optional[str] = None,
    video_purpose: Optional[str] = None,
    skip_video_generation: bool = False,
) -> Dict[str, Any]:
    """
    重要地点解析を実行する

    Args:
        job_id (str): ジョブUUID
        race_id (str): 大会ID
        target_finish_time (str): 目標完走時間 (HH:MM:SS形式)
        race_experience (str, optional): 過去のレース経験
        video_purpose (str, optional): 動画の目的
        skip_video_generation (bool): 動画生成をスキップするかどうか

    Returns:
        Dict[str, Any]: AI解析結果
    """
    try:
        logger.info(f"重要地点解析開始: job_id={job_id}, race_id={race_id}")

        # 1. Cloud Storageから大会のコース情報を取得
        course_data = _load_course_data(race_id)
        if not course_data:
            raise ValueError(f"大会データが見つかりません: {race_id}")

        # 2. トレーニングデータが存在する場合、解析を実行
        training_analysis_result = _analyze_training_data_if_exists(job_id)

        # 3. 天気予報データを取得（主要地点の気象情報）
        weather_data = _get_weather_data_for_course(course_data, target_finish_time)

        # 4. プロンプトを作成してVertex AI Geminiに送信
        analysis_result = _analyze_with_gemini(
            race_id,
            course_data,
            weather_data,
            target_finish_time,
            race_experience,
            video_purpose,
            training_analysis_result,
        )

        # 5. Cloud Storageに解析結果を保存
        _save_analysis_result(job_id, analysis_result)

        # 6. 動画生成処理を開始（スキップされない場合のみ）
        if not skip_video_generation:
            _start_video_generation(job_id, analysis_result)
        else:
            logger.info(f"動画生成をスキップしました: job_id={job_id}")

        logger.info(f"重要地点解析完了: job_id={job_id}")
        return analysis_result

    except Exception as e:
        logger.error(f"重要地点解析でエラーが発生しました: job_id={job_id}, error={e}")
        raise


def _load_course_data(race_id: str) -> Optional[Dict[str, Any]]:
    """大会のコース情報を読み込む"""
    try:
        # Cloud Storageから読み込み
        _, bucket = get_gcs_client_and_bucket()
        blob = bucket.blob("conf/race_master.json")

        if not blob.exists():
            logger.error(f"Cloud Storageにrace_master.jsonが見つかりません")
            return None

        content = blob.download_as_text()
        race_master = json.loads(content)

        return race_master.get(race_id)
    except Exception as e:
        logger.error(f"コースデータの読み込みでエラー: race_id={race_id}, error={e}")
        return None


def _analyze_training_data_if_exists(job_id: str) -> Optional[Dict[str, Any]]:
    """トレーニングデータが存在する場合は解析を実行"""
    try:
        _, bucket = get_gcs_client_and_bucket()
        training_data_path = f"data/{job_id}/training_data.csv"
        blob = bucket.blob(training_data_path)

        if blob.exists():
            logger.info(
                f"トレーニングデータが存在するため解析を実行: {training_data_path}"
            )
            csv_content = blob.download_as_text(encoding="utf-8")
            return analyze_training_data_from_csv(csv_content)
        else:
            logger.info("トレーニングデータが存在しません")
            return None

    except Exception as e:
        logger.warning(f"トレーニングデータ解析でエラー: job_id={job_id}, error={e}")
        return None


def _get_weather_data_for_course(
    course_data: Dict[str, Any], target_finish_time: str
) -> List[Dict[str, Any]]:
    """コースの主要地点での気象情報を取得"""
    weather_data = []

    try:
        # 大会の日時情報を取得
        race_date = course_data.get("race_date")
        start_time = course_data.get("start_time")

        # 目標完走時間から通過予定時刻を計算
        target_hours, target_minutes, target_seconds = map(
            int, target_finish_time.split(":")
        )
        target_total_minutes = target_hours * 60 + target_minutes + target_seconds / 60

        get_temp_per_distance = 2
        key_distances = [d for d in range(0, 43, get_temp_per_distance)]

        for distance in key_distances:
            # その地点の通過予定時刻を計算
            passage_time_minutes = (distance / 42.195) * target_total_minutes
            passage_hours = int(passage_time_minutes // 60)
            passage_minutes = int(passage_time_minutes % 60)

            # 大会開始時刻に通過時間を加算
            start_hour, start_minute = map(int, start_time.split(":"))
            actual_hour = start_hour + passage_hours
            actual_minute = start_minute + passage_minutes

            if actual_minute >= 60:
                actual_hour += 1
                actual_minute -= 60

            # その距離に最も近いコースポイントを見つける
            course_points = course_data.get("course_points", [])
            closest_point = min(
                course_points, key=lambda p: abs(p.get("distance_km", 0) - distance)
            )

            if closest_point:
                # 気象情報を取得
                try:
                    target_datetime = datetime.strptime(
                        f"{race_date} {actual_hour:02d}:{actual_minute:02d}",
                        "%Y-%m-%d %H:%M",
                    )

                    weather_info = get_weather_forecast_data(
                        closest_point["latitude"],
                        closest_point["longitude"],
                        target_datetime,
                    )

                    if weather_info:
                        weather_data.append(
                            {
                                "distance_km": distance,
                                "weather": weather_info,
                                "location": closest_point.get(
                                    "description", f"{distance}km地点"
                                ),
                            }
                        )

                except Exception as e:
                    logger.warning(
                        f"気象データ取得エラー: distance={distance}, error={e}"
                    )

    except Exception as e:
        logger.error(f"気象データ取得処理でエラー: {e}")

    return weather_data


def _analyze_with_gemini(
    race_id: str,
    course_data: Dict[str, Any],
    weather_data: List[Dict[str, Any]],
    target_finish_time: str,
    race_experience: Optional[str],
    video_purpose: Optional[str],
    training_analysis_result: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Vertex AI Geminiで重要地点解析を実行"""

    # Generative AI APIの認証を設定
    try:
        from google.auth import default
        from google.oauth2 import service_account
        import os

        # 必要なスコープを設定
        scopes = [
            "https://www.googleapis.com/auth/cloud-platform",
            "https://www.googleapis.com/auth/generative-language.retriever",
            "https://www.googleapis.com/auth/generative-language",
        ]

        # Cloud Run環境での認証
        if os.getenv("DOCKER_ENV") or os.getenv("K_SERVICE"):
            credentials, project = default(scopes=scopes)
            logger.info("Cloud Run環境でGenerative AI API認証を設定")
        elif os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
            credentials = service_account.Credentials.from_service_account_file(
                os.environ["GOOGLE_APPLICATION_CREDENTIALS"], scopes=scopes
            )
            logger.info("サービスアカウントでGenerative AI API認証を設定")
        else:
            credentials, project = default(scopes=scopes)
            logger.info("デフォルト認証でGenerative AI API認証を設定")

        # Google Generative AI APIの認証を設定
        import google.auth.transport.requests

        auth_req = google.auth.transport.requests.Request()
        credentials.refresh(auth_req)

        # 認証情報をGenerative AI SDKに設定
        genai.configure(credentials=credentials)

    except Exception as e:
        logger.error(f"Generative AI API認証設定エラー: {e}")
        raise

    llm_settings = load_llm_settings()
    func_settings = llm_settings["func_settings"]["important_points_analysis"]
    model_name = func_settings["model"]
    temperature = func_settings["temperature"]
    max_output_tokens = func_settings["max_output_tokens"]

    # プロンプトファイルの読み込み
    sys_prompt_path = os.path.join(
        os.path.dirname(__file__), "sys_prompt", "important_points_analysis.txt"
    )
    user_prompt_path = os.path.join(
        os.path.dirname(__file__), "user_prompt", "important_points_analysis.txt"
    )

    with open(sys_prompt_path, "r", encoding="utf-8") as f:
        sys_prompt = f.read()
    with open(user_prompt_path, "r", encoding="utf-8") as f:
        user_prompt_template = f.read()

    # ユーザープロンプトに実際のデータを埋め込み
    user_prompt = user_prompt_template.format(
        race_id=race_id,
        race_name=course_data.get("race_name", ""),
        race_date=course_data.get("race_date", ""),
        start_time=course_data.get("start_time", ""),
        target_finish_time=target_finish_time,
        race_experience=race_experience or "未入力",
        video_purpose=video_purpose or "未入力",
        training_analysis_result=(
            json.dumps(training_analysis_result, ensure_ascii=False, indent=2)
            if training_analysis_result
            else "トレーニングデータなし"
        ),
        course_data=json.dumps(course_data, ensure_ascii=False, indent=2),
        weather_data=json.dumps(weather_data, ensure_ascii=False, indent=2),
    )
    logger.debug(f"ユーザープロンプト:\n{user_prompt}")

    try:
        model = genai.GenerativeModel(
            model_name=model_name, system_instruction=sys_prompt
        )

        response = model.generate_content(
            user_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                response_mime_type="application/json",
            ),
        )

        # レスポンス検証
        if not response.text:
            raise ValueError("重要地点解析AI: レスポンスが空です。")

        # JSONとしてパース
        try:
            logger.info(f"Gemini APIレスポンス（最初の500文字）: {response.text[:500]}")
            result = json.loads(response.text)

            # analyzed_atフィールドを現在時刻で設定
            result["analyzed_at"] = datetime.now(timezone.utc).isoformat()

            return result

        except json.JSONDecodeError as e:
            logger.error(f"JSONデコードエラー - レスポンス全文: {response.text}")
            raise RuntimeError(f"重要地点解析AI: JSONデコード失敗 - {e}")

    except Exception as e:
        logger.error(f"Gemini API呼び出しでエラー: {e}")
        raise


def _save_analysis_result(job_id: str, analysis_result: Dict[str, Any]) -> None:
    """解析結果をCloud Storageに保存"""
    try:
        _, bucket = get_gcs_client_and_bucket()

        # important_points.jsonとして保存
        blob_path = f"data/{job_id}/important_points.json"
        blob = bucket.blob(blob_path)

        json_content = json.dumps(analysis_result, ensure_ascii=False, indent=2)
        blob.upload_from_string(json_content, content_type="application/json")

        logger.info(f"重要地点解析結果を保存: {blob_path}")

    except Exception as e:
        logger.error(f"解析結果保存でエラー: job_id={job_id}, error={e}")
        raise


def _start_video_generation(job_id: str, analysis_result: Dict[str, Any]) -> None:
    """重要地点の動画生成を開始（Cloud Run Jobs対応）"""
    try:
        logger.info(f"動画生成開始: job_id={job_id}")

        # 動画生成が無効化されている場合はスキップ
        if os.getenv("DISABLE_VIDEO_GENERATION", "false").lower() == "true":
            logger.info("動画生成は無効化されています - DISABLE_VIDEO_GENERATION=true")
            return

        # Cloud Run環境かどうかを確認
        is_cloud_run = os.getenv("DOCKER_ENV") or os.getenv("K_SERVICE")

        if is_cloud_run:
            # Cloud Run Serviceの場合：バックグラウンドジョブを開始
            logger.info("Cloud Run環境のため、バックグラウンドジョブで動画生成を実行")
            _submit_cloud_run_job(job_id, "video_generation")
        else:
            # ローカル環境の場合：従来通りの処理
            logger.info("ローカル環境のため、直接動画生成を実行")
            _run_video_generation_local(job_id, analysis_result)

    except Exception as e:
        logger.warning(f"動画生成処理でエラー: job_id={job_id}, error={e}")
        # 動画生成エラーは重要地点解析自体の失敗とはしない
        pass


def _submit_cloud_run_job(job_id: str, job_type: str) -> None:
    """Cloud Run Jobを投入"""
    try:
        import subprocess

        project_id = os.getenv("GCP_PROJECT_ID", "future-run")
        region = os.getenv("GCP_LOCATION", "us-central1")

        # Cloud Run Job の実行
        job_name = f"future-run-{job_type}-{job_id[:8]}"

        cmd = [
            "gcloud",
            "run",
            "jobs",
            "execute",
            job_name,
            f"--region={region}",
            f"--args=--job-type={job_type},--job-id={job_id}",
            "--wait",
        ]

        logger.info(f"Cloud Run Job実行: {' '.join(cmd)}")

        # 非同期でジョブを投入（waitなし）
        subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        logger.info(f"Cloud Run Job投入完了: {job_name}")

    except Exception as e:
        logger.error(f"Cloud Run Job投入でエラー: {e}")
        # フォールバック：ローカル処理に切り替え
        logger.info("フォールバックとしてローカル処理を実行")
        # 解析結果を再読み込み
        analysis_result = _load_analysis_result(job_id)
        if analysis_result:
            _run_video_generation_local(job_id, analysis_result)


def _save_analysis_result(job_id: str, analysis_result: Dict[str, Any]) -> None:
    """解析結果をCloud Storageに保存"""
    try:
        import json

        _, bucket = get_gcs_client_and_bucket()
        blob = bucket.blob(f"data/{job_id}/important_points.json")

        content = json.dumps(analysis_result, ensure_ascii=False, indent=2)
        blob.upload_from_string(content, content_type="application/json")

        logger.info(f"解析結果を保存しました: job_id={job_id}")

    except Exception as e:
        logger.error(f"解析結果保存でエラー: {e}")


def _load_analysis_result(job_id: str) -> Dict[str, Any]:
    """解析結果をCloud Storageから読み込み"""
    try:
        _, bucket = get_gcs_client_and_bucket()
        blob = bucket.blob(f"data/{job_id}/important_points.json")

        if blob.exists():
            content = blob.download_as_text()
            return json.loads(content)
        else:
            logger.warning(f"解析結果が見つかりません: {job_id}")
            return {}

    except Exception as e:
        logger.error(f"解析結果読み込みでエラー: {e}")
        return {}


def _run_video_generation_local(job_id: str, analysis_result: Dict[str, Any]) -> None:
    """ローカル環境での動画生成（従来の処理）"""
    try:
        video_generator = VideoGenerator()

        # 解析結果から重要地点の動画プロンプトを取得
        important_points = analysis_result.get("important_points", [])

        # 動画生成数を制限（環境変数から取得）
        max_videos = int(os.getenv("VIDEO_NUM", "2"))
        video_points = important_points[:max_videos]

        logger.info(f"動画生成対象: {len(video_points)}件")

        completed_count = 0
        failed_count = 0

        # シーケンシャル処理（安定性重視）
        for i, point in enumerate(video_points):
            try:
                point_name = point.get("point_name", f"地点{i+1}")
                point_id = point.get("point_id", f"point_{i+1}")

                logger.info(f"動画生成開始 ({i+1}/{len(video_points)}): {point_name}")

                # 地点データを適切な形式に変換
                point_data = {
                    "kilometer": point.get("kilometer", None),
                    "location": point.get("point_name", None),
                    "advice": point.get("advice", None),
                    # 気象情報
                    "temperature": point.get("temperature", None),
                    "apparent_temperature": point.get("apparent_temperature", None),
                    "humidity": point.get("humidity", None),
                    "wind_strength": point.get("wind_strength", None),
                    "wind_direction": point.get("wind_direction", None),
                    # 標高差情報
                    "elevation": point.get("elevation", 0),
                    "elevation_change": point.get("elevation_change", "平坦"),
                    # 周辺環境情報
                    "surroundings": point.get("surroundings", "一般的なマラソンコース"),
                }

                # 動画生成
                detailed_prompt = video_generator.create_detailed_prompt(point_data)
                saved_path = video_generator.generate_video(
                    prompt=detailed_prompt, job_id=job_id, point_id=point_id
                )

                if saved_path:
                    point["video_path"] = saved_path
                    point["video_status"] = "completed"
                    completed_count += 1
                    logger.info(f"動画生成成功: {point_name}")
                else:
                    point["video_status"] = "failed"
                    point["video_error"] = "保存パスが取得できませんでした"
                    failed_count += 1
                    logger.warning(f"動画生成失敗: {point_name}")

            except Exception as e:
                point["video_status"] = "failed"
                point["video_error"] = str(e)
                failed_count += 1
                logger.warning(f"動画生成失敗: {point_name}, error={e}")

        # 更新された解析結果を再保存
        _save_analysis_result(job_id, analysis_result)

        logger.info(f"動画生成完了: 成功={completed_count}, 失敗={failed_count}")

        # 動画編集処理を開始
        if completed_count > 0:
            try:
                logger.info(f"動画編集処理開始: job_id={job_id}")

                editor = VideoEditor()
                edit_result = editor.edit_videos_with_analysis_data(
                    job_id, analysis_result
                )
                logger.info(f"動画編集処理完了: {edit_result}")
            except Exception as e:
                logger.error(f"動画編集処理でエラー: job_id={job_id}, error={e}")
        else:
            logger.warning(
                f"動画編集処理はスキップされました: 生成成功数が不十分 (成功={completed_count}, 必要={len(video_points)})"
            )

    except Exception as e:
        logger.error(f"ローカル動画生成でエラー: {e}")
        raise


# テスト用のメイン関数
if __name__ == "__main__":
    test_job_id = str(uuid.uuid4())
    test_race_id = "kanazawa_marathon_2025"
    test_target_time = "04:00:00"

    try:
        result = analyze_important_points(
            job_id=test_job_id,
            race_id=test_race_id,
            target_finish_time=test_target_time,
            race_experience="フルマラソン2回完走経験あり",
            video_purpose="観光地の状況を知りたい",
        )

        print("重要地点解析結果:")
        print(json.dumps(result, ensure_ascii=False, indent=2))

    except Exception as e:
        print(f"エラー: {e}")
