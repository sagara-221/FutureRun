"""
Cloud Run Jobs用の処理実行ファイル
重い処理（動画生成、編集）をバックグラウンドで実行
7. 重要地点解析処理
  10. 天気予報データ処理
  11. トレーニングデータ解析処理
8. 動画生成処理
9. 動画編集処理
"""

import os
import sys
import json
import logging
import argparse
from typing import Dict, Any

# ログ設定
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# 必要なモジュールをインポート
from important_points_analysis import analyze_important_points
from create_video import VideoGenerator
from video_editor import VideoEditor
from utils import get_gcs_client_and_bucket


def run_video_generation_job(
    job_id: str, analysis_result: Dict[str, Any]
) -> Dict[str, Any]:
    """動画生成ジョブの実行"""
    try:
        logger.info(f"動画生成ジョブ開始: job_id={job_id}")

        # ジョブステータスを更新
        _update_job_status(job_id, "video_generation", "running")

        video_generator = VideoGenerator()

        # 重要地点データを取得
        important_points = analysis_result.get("important_points", [])

        # 動画生成数の制限（環境変数から取得）
        max_videos = int(os.getenv("VIDEO_NUM", "4"))
        video_points = important_points[:max_videos]

        logger.info(f"動画生成対象: {len(video_points)}件")

        generated_videos = []
        failed_videos = []

        # シーケンシャル処理（安定性重視）
        for i, point in enumerate(video_points):
            try:
                point_name = point.get("point_name", f"地点{i+1}")
                point_id = point.get("point_id", f"point_{i+1}")

                logger.info(f"動画生成開始 ({i+1}/{len(video_points)}): {point_name}")

                # 地点データを適切な形式に変換
                point_data = {
                    "kilometer": point.get("kilometer", 0),
                    "location": point.get("point_name", "不明な場所"),
                    "advice": point.get("advice", "ペースを維持してください"),
                }

                # 動画生成
                detailed_prompt = video_generator.create_detailed_prompt(point_data)
                saved_path = video_generator.generate_video(
                    prompt=detailed_prompt, job_id=job_id, point_id=point_id
                )

                if saved_path:
                    point["video_path"] = saved_path
                    point["video_status"] = "completed"
                    generated_videos.append(point_id)
                    logger.info(f"動画生成成功: {point_name}")
                else:
                    point["video_status"] = "failed"
                    point["video_error"] = "保存パスが取得できませんでした"
                    failed_videos.append(point_id)
                    logger.warning(f"動画生成失敗: {point_name}")

            except Exception as e:
                point["video_status"] = "failed"
                point["video_error"] = str(e)
                failed_videos.append(point.get("point_id", f"point_{i+1}"))
                logger.error(f"動画生成エラー: {point_name}, error={e}")

        # 結果を保存
        analysis_result["important_points"] = important_points
        _save_analysis_result(job_id, analysis_result)

        result = {
            "job_id": job_id,
            "status": "completed",
            "generated_videos": generated_videos,
            "failed_videos": failed_videos,
            "total_generated": len(generated_videos),
            "total_failed": len(failed_videos),
        }

        # ジョブステータスを更新
        _update_job_status(job_id, "video_generation", "completed", result)

        logger.info(
            f"動画生成ジョブ完了: 成功={len(generated_videos)}, 失敗={len(failed_videos)}"
        )
        return result

    except Exception as e:
        error_msg = f"動画生成ジョブでエラー: {e}"
        logger.error(error_msg)
        _update_job_status(job_id, "video_generation", "failed", {"error": str(e)})
        raise


def run_video_editing_job(
    job_id: str, analysis_result: Dict[str, Any]
) -> Dict[str, Any]:
    """動画編集ジョブの実行"""
    try:
        logger.info(f"動画編集ジョブ開始: job_id={job_id}")

        # ジョブステータスを更新
        _update_job_status(job_id, "video_editing", "running")

        editor = VideoEditor()
        edit_result = editor.edit_videos_with_analysis_data(job_id, analysis_result)

        # ジョブステータスを更新
        _update_job_status(job_id, "video_editing", "completed", edit_result)

        logger.info(f"動画編集ジョブ完了: {edit_result}")
        return edit_result

    except Exception as e:
        error_msg = f"動画編集ジョブでエラー: {e}"
        logger.error(error_msg)
        _update_job_status(job_id, "video_editing", "failed", {"error": str(e)})
        raise


def _save_analysis_result(job_id: str, analysis_result: Dict[str, Any]) -> None:
    """解析結果をCloud Storageに保存"""
    try:
        _, bucket = get_gcs_client_and_bucket()
        blob_path = f"data/{job_id}/important_points.json"
        blob = bucket.blob(blob_path)

        json_content = json.dumps(analysis_result, ensure_ascii=False, indent=2)
        blob.upload_from_string(json_content, content_type="application/json")

        logger.info(f"解析結果を保存: {blob_path}")

    except Exception as e:
        logger.error(f"解析結果保存でエラー: {e}")
        raise


def _update_job_status(
    job_id: str, job_type: str, status: str, result: Dict[str, Any] = None
) -> None:
    """ジョブステータスをCloud Storageに保存"""
    try:
        _, bucket = get_gcs_client_and_bucket()
        blob_path = f"data/{job_id}/job_status_{job_type}.json"
        blob = bucket.blob(blob_path)

        status_data = {
            "job_id": job_id,
            "job_type": job_type,
            "status": status,
            "updated_at": json.dumps(datetime.now(timezone.utc), default=str),
            "result": result or {},
        }

        json_content = json.dumps(status_data, ensure_ascii=False, indent=2)
        blob.upload_from_string(json_content, content_type="application/json")

        logger.info(f"ジョブステータス更新: {job_type}={status}")

    except Exception as e:
        logger.error(f"ジョブステータス更新でエラー: {e}")


def main():
    """メイン処理"""
    # Cloud Run環境での認証設定
    logger.info("Cloud Run Jobs環境で実行中 - サービスアカウント認証を使用")
    # Cloud Run環境では自動的にサービスアカウントが設定される
    # 認証ファイルの環境変数を削除
    if "GOOGLE_APPLICATION_CREDENTIALS" in os.environ:
        del os.environ["GOOGLE_APPLICATION_CREDENTIALS"]

    parser = argparse.ArgumentParser(description="Cloud Run Jobs用処理実行")
    parser.add_argument(
        "--job-type",
        required=True,
        choices=["video_generation", "video_editing", "full_analysis"],
    )
    parser.add_argument("--job-id", required=True, help="ジョブID")
    parser.add_argument("--race-id", help="大会ID（full_analysis時に必要）")
    parser.add_argument("--target-time", help="目標時間（full_analysis時に必要）")
    parser.add_argument("--race-experience", help="レース経験")
    parser.add_argument("--video-purpose", help="動画の目的")

    args = parser.parse_args()

    try:
        if args.job_type == "full_analysis":
            # 重要地点解析から動画生成まで一括実行
            logger.info(f"重要地点解析ジョブ開始: {args.job_id}")

            analysis_result = analyze_important_points(
                job_id=args.job_id,
                race_id=args.race_id,
                target_finish_time=args.target_time,
                race_experience=args.race_experience,
                video_purpose=args.video_purpose,
            )

            # 動画生成ジョブを実行
            video_result = run_video_generation_job(args.job_id, analysis_result)

            # 動画編集ジョブを実行（生成成功時のみ）
            if video_result.get("total_generated", 0) > 0:
                edit_result = run_video_editing_job(args.job_id, analysis_result)
            else:
                logger.warning("動画生成が成功しなかったため、編集をスキップ")

        elif args.job_type == "video_generation":
            # 解析結果を読み込み
            _, bucket = get_gcs_client_and_bucket()
            blob = bucket.blob(f"data/{args.job_id}/important_points.json")

            if not blob.exists():
                raise FileNotFoundError("重要地点解析結果が見つかりません")

            analysis_result = json.loads(blob.download_as_text())
            video_result = run_video_generation_job(args.job_id, analysis_result)

            # 動画生成が成功した場合、続けて動画編集も実行
            if video_result.get("total_generated", 0) > 0:
                logger.info("動画生成成功、続けて動画編集を実行")
                edit_result = run_video_editing_job(args.job_id, analysis_result)
                logger.info(f"動画編集完了: {edit_result}")
            else:
                logger.warning("動画生成が成功しなかったため、編集をスキップ")

        elif args.job_type == "video_editing":
            # 解析結果を読み込み
            _, bucket = get_gcs_client_and_bucket()
            blob = bucket.blob(f"data/{args.job_id}/important_points.json")

            if not blob.exists():
                raise FileNotFoundError("重要地点解析結果が見つかりません")

            analysis_result = json.loads(blob.download_as_text())
            run_video_editing_job(args.job_id, analysis_result)

        logger.info(f"ジョブ実行完了: {args.job_type}")
        sys.exit(0)

    except Exception as e:
        logger.error(f"ジョブ実行でエラー: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # 必要なインポートを追加
    from datetime import datetime, timezone

    main()
