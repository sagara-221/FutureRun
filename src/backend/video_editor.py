"""
09_動画編集処理機能
- 生成された5本の個別動画にテロップを挿入し、走り方アドバイスを表示する
- 編集済み個別動画を結合して、最終的な完全版動画を作成する
- 編集済み動画をCloud Storageに保存し、ユーザーがアクセス可能にする
"""

import os
import sys
import subprocess
import tempfile
import json
import logging
from pathlib import Path
from textwrap import dedent
from typing import Dict, Any

from dotenv import load_dotenv

from utils import get_gcs_client_and_bucket

# 環境変数を読み込み
load_dotenv()

logger = logging.getLogger(__name__)

# 字幕設定
SUBTITLE_BOTTOM_MARGIN = 90  # 画面下からの余白
SUBTITLE_FONTSIZE = 24
SUBTITLE_FONTCOLOR = "white"
SUBTITLE_BOXCOLOR = "0x000000AA"
SUBTITLE_BOXBORDER_WIDTH = 18
SUBTITLE_FONTFILE = os.getenv("SUBTITLE_FONTFILE")

# 角にある小さなテキスト設定
CORNER_PADDING_X = 20
CORNER_PADDING_Y = 20
CORNER_FONTSIZE = 16
CORNER_FONTCOLOR = "white"
CORNER_BOXCOLOR = "0x000000AA"
CORNER_BOXBORDER_WIDTH = 10

# テロップの改行設定
MAX_CHARS_PER_LINE = 40  # 1行あたりの最大文字数
MIN_CHARS_PER_LINE = 25  # 1行あたりの最小文字数
LINE_HEIGHT_FACTOR = 1.3  # 行間の調整

# フォント候補（日本語対応を優先、macOS、Linux/Docker対応）
FONT_CANDIDATES = [
    # macOS - 日本語対応フォント
    Path("/System/Library/Fonts/Hiragino Sans W6.ttc"),
    Path("/System/Library/Fonts/Hiragino Sans W3.ttc"),
    Path("/System/Library/Fonts/ヒラギノ角ゴシック W6.ttc"),
    Path("/System/Library/Fonts/NotoSansCJK-Regular.ttc"),
    Path("/Library/Fonts/NotoSansCJKjp-Regular.otf"),
    Path("/Library/Fonts/Arial Unicode.ttf"),
    # Linux/Docker - 日本語対応フォント（Noto CJK最優先）
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJKjp-Regular.otf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansCJKjp-Regular.otf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansJP-Regular.otf"),
    Path("/usr/share/fonts/opentype/noto/NotoSansJP-Regular.otf"),
    # Docker環境用（よく使われるパス）
    Path("/app/fonts/NotoSansCJK-Regular.ttc"),
    Path("/fonts/NotoSansCJK-Regular.ttc"),
    # フォールバック（英語のみだが最低限表示される）
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
    Path("/usr/share/fonts/liberation/LiberationSans-Regular.ttf"),
    Path("/usr/share/fonts/liberation/LiberationSans-Bold.ttf"),
]


class VideoEditor:
    """動画編集処理を行うクラス"""

    def __init__(self):
        self.storage_client, self.bucket = get_gcs_client_and_bucket()

    def edit_all_videos(
        self, job_id: str, analysis_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        AI解析結果に基づいて全ての動画を編集する

        Args:
            job_id (str): ジョブID
            analysis_data (Dict[str, Any]): AI解析結果データ

        Returns:
            Dict[str, Any]: 編集結果
        """
        try:
            logger.info(f"動画編集開始: job_id={job_id}")

            # important_pointsまたはimportant_pointsを探す
            important_points = analysis_data.get("important_points")
            if important_points is None:
                important_points = analysis_data.get("important_points")

            if not important_points:
                raise ValueError("重要地点情報が見つかりません")

            return self._edit_videos_with_data(job_id, important_points)

        except Exception as e:
            logger.error(f"動画編集処理エラー: job_id={job_id}, error={e}")
            raise

    def edit_videos_with_analysis_data(
        self, job_id: str, analysis_data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        渡されたAI解析結果に基づいて全ての動画を編集する

        Args:
            job_id (str): ジョブID
            analysis_data (Dict[str, Any]): AI解析結果データ

        Returns:
            Dict[str, Any]: 編集結果
        """
        try:
            logger.info(f"動画編集開始 (データ渡し): job_id={job_id}")

            important_points = analysis_data.get("important_points")

            return self._edit_videos_with_data(job_id, important_points)

        except Exception as e:
            logger.error(f"動画編集処理エラー: job_id={job_id}, error={e}")
            raise

    def _edit_videos_with_data(self, job_id: str, important_points) -> Dict[str, Any]:
        """
        重要地点データに基づいて動画編集を実行する共通処理

        Args:
            job_id (str): ジョブID
            important_points: 重要地点データ（リストまたは辞書）

        Returns:
            Dict[str, Any]: 編集結果
        """
        edited_videos = []

        # important_pointsがリストの場合とディクトの場合を判別
        if isinstance(important_points, list):
            # リスト形式の場合
            for point_data in important_points:
                point_id = point_data.get("point_id", "")
                advice_text = point_data.get("advice", "")
                kilometer = point_data.get("kilometer", 0)

                if not point_id or not advice_text:
                    logger.warning(f"不完全な重要地点データをスキップ: {point_data}")
                    continue

                try:
                    edited_uri = self._edit_single_video(
                        job_id, point_id, kilometer, advice_text
                    )
                    edited_videos.append(
                        {
                            "point_id": point_id,
                            "kilometer": kilometer,
                            "original_uri": f"gs://{self.bucket.name}/data/{job_id}/video/raw/{point_id}.mp4",
                            "edited_uri": edited_uri,
                        }
                    )
                    logger.info(
                        f"動画編集完了: point_id={point_id}, kilometer={kilometer}km"
                    )
                except Exception as e:
                    logger.error(f"動画編集エラー: point_id={point_id}, error={e}")
                    continue
        elif isinstance(important_points, dict):
            # 辞書形式の場合（従来のロジック）
            for point_id, point_data in important_points.items():
                advice_text = point_data.get("advice", "")
                kilometer = point_data.get("kilometer", 0)

                if not point_id or not advice_text:
                    logger.warning(f"不完全な重要地点データをスキップ: {point_data}")
                    continue

                try:
                    edited_uri = self._edit_single_video(
                        job_id, point_id, kilometer, advice_text
                    )
                    edited_videos.append(
                        {
                            "point_id": point_id,
                            "kilometer": kilometer,
                            "original_uri": f"gs://{self.bucket.name}/data/{job_id}/video/raw/{point_id}.mp4",
                            "edited_uri": edited_uri,
                        }
                    )
                    logger.info(
                        f"動画編集完了: point_id={point_id}, kilometer={kilometer}km"
                    )
                except Exception as e:
                    logger.error(f"動画編集エラー: point_id={point_id}, error={e}")
                    continue
        else:
            raise ValueError(
                f"important_pointsの形式が不正です: {type(important_points)}"
            )

        result = {
            "job_id": job_id,
            "status": "completed",
            "edited_videos": edited_videos,
            "total_videos": len(edited_videos),
        }

        logger.info(f"全動画編集完了: job_id={job_id}, 編集数={len(edited_videos)}")
        return result

    def _edit_single_video(
        self, job_id: str, point_id: str, km: float, advice_text: str
    ) -> str:
        """単一の動画を編集する"""
        # 入力動画のパス
        input_blob_path = f"data/{job_id}/video/raw/{point_id}.mp4"
        input_blob = self.bucket.blob(input_blob_path)

        if not input_blob.exists():
            raise FileNotFoundError(f"動画ファイルが見つかりません: {input_blob_path}")

        # 出力動画のパス
        output_blob_path = f"data/{job_id}/video/completed/{point_id}.mp4"
        output_blob = self.bucket.blob(output_blob_path)

        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir_path = Path(tmpdir)
            input_path = tmpdir_path / "input.mp4"
            output_path = tmpdir_path / "output.mp4"

            # 動画をダウンロード
            input_blob.download_to_filename(input_path)

            # 動画の長さを取得
            duration_seconds = self._probe_video_duration(input_path)

            # 字幕フィルターを構築
            vf_filter = self._build_subtitle_filter(
                advice_text, duration_seconds, f"{km}km地点"
            )

            # FFmpegで動画を編集
            self._run_ffmpeg(input_path, output_path, vf_filter)

            # 編集済み動画をアップロード
            output_blob.upload_from_filename(output_path)

        return f"gs://{self.bucket.name}/{output_blob_path}"

    def _probe_video_duration(self, video_path: Path) -> float:
        """FFprobeを使用して動画の長さを取得"""
        cmd = [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(video_path),
        ]

        try:
            result = subprocess.run(
                cmd,
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(
                f"ffprobeによる動画長の取得に失敗しました: {video_path}"
            ) from exc

        output = result.stdout.strip()
        try:
            duration = float(output)
        except ValueError as exc:
            raise RuntimeError(
                f"動画の長さを数値に変換できませんでした: '{output}'"
            ) from exc

        if duration <= 0:
            raise ValueError("動画の長さが不正です。")

        return duration

    def _resolve_font_file(self) -> str:
        """使用可能なフォントファイルを解決"""
        if SUBTITLE_FONTFILE:
            user_font = Path(SUBTITLE_FONTFILE).expanduser()
            if user_font.exists():
                logger.info(f"ユーザー指定フォントを使用: {user_font}")
                return str(user_font)
            logger.warning(f"指定したフォントファイルが見つかりません: {user_font}")

        # フォント候補をチェック
        for candidate in FONT_CANDIDATES:
            if candidate.exists():
                logger.info(f"使用するフォント: {candidate}")
                return str(candidate)
            else:
                logger.debug(f"フォントが見つかりません: {candidate}")

        # 最後の手段として、システムでfontconfigを使用してフォントを探す
        try:
            # fc-listコマンドでCJKフォントを探す
            result = subprocess.run(
                ["fc-list", ":lang=ja", "family"],
                capture_output=True,
                text=True,
                check=True,
            )
            if result.stdout.strip():
                # 最初に見つかった日本語フォントを使用
                font_families = result.stdout.strip().split("\n")
                logger.info(f"fc-listで見つかった日本語フォント: {font_families[0]}")
                return font_families[0].split(",")[0]  # ファミリー名の最初の部分を使用
        except (subprocess.CalledProcessError, FileNotFoundError):
            logger.warning("fc-listコマンドでフォント検索に失敗")

        raise FileNotFoundError(
            "日本語対応フォントが見つかりませんでした。以下を確認してください：\n"
            "1. SUBTITLE_FONTFILE 環境変数でフォントパスを指定\n"
            "2. システムにNoto Sans CJKフォントをインストール\n"
            "3. Dockerの場合は、フォントファイルをコンテナに含める"
        )

    def _build_subtitle_filter(
        self, advice_text: str, duration_seconds: float, corner_text: str = ""
    ) -> str:
        """字幕フィルターを構築（テキストを前半・後半に分けて表示）"""
        if duration_seconds <= 0:
            raise ValueError("動画の長さが不正です。")

        fontfile_path = self._resolve_font_file()
        clean_text = dedent(advice_text or "").strip()

        if not clean_text:
            raise ValueError("有効なアドバイステキストが設定されていません。")

        # テキストを前半と後半に分割
        first_part, second_part = self._split_text_for_timing(clean_text)

        # デバッグ情報
        logger.info(f"Original text: {clean_text}")
        logger.info(f"First part: {first_part}")
        logger.info(f"Second part: {second_part}")

        # タイミング計算
        switch_gap = 0.2  # 切り替え間隔（秒）
        first_end = (duration_seconds / 2) - (switch_gap / 2)
        second_start = (duration_seconds / 2) + (switch_gap / 2)

        logger.info(
            f"Duration: {duration_seconds}s, First: 0-{first_end}s, Gap: {first_end}-{second_start}s, Second: {second_start}-{duration_seconds}s"
        )

        draw_filters = []

        # 前半のテロップ
        if first_part:
            escaped_first = (
                first_part.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")
            )
            first_subtitle_args = [
                f"text='{escaped_first}'",
                "x=(w-text_w)/2",
                f"y=h-text_h-{SUBTITLE_BOTTOM_MARGIN}",
                f"fontsize={SUBTITLE_FONTSIZE}",
                f"fontcolor={SUBTITLE_FONTCOLOR}",
                "box=1",
                f"boxcolor={SUBTITLE_BOXCOLOR}",
                f"boxborderw={max(1, SUBTITLE_BOXBORDER_WIDTH)}",
                f"fontfile={fontfile_path}",
                f"enable=between(t\\,0\\,{first_end})",
            ]
            draw_filters.append("drawtext=" + ":".join(first_subtitle_args))

        # 後半のテロップ
        if second_part:
            escaped_second = (
                second_part.replace("\\", "\\\\")
                .replace("'", "\\'")
                .replace(":", "\\:")
            )
            second_subtitle_args = [
                f"text='{escaped_second}'",
                "x=(w-text_w)/2",
                f"y=h-text_h-{SUBTITLE_BOTTOM_MARGIN}",
                f"fontsize={SUBTITLE_FONTSIZE}",
                f"fontcolor={SUBTITLE_FONTCOLOR}",
                "box=1",
                f"boxcolor={SUBTITLE_BOXCOLOR}",
                f"boxborderw={max(1, SUBTITLE_BOXBORDER_WIDTH)}",
                f"fontfile={fontfile_path}",
                f"enable=between(t\\,{second_start}\\,{duration_seconds})",
            ]
            draw_filters.append("drawtext=" + ":".join(second_subtitle_args))

        # 角の小さなテキスト（距離情報表示・全体を通して表示）
        if corner_text:
            escaped_corner = (
                corner_text.replace("\\", "\\\\")
                .replace("'", "\\'")
                .replace(":", "\\:")
            )
            corner_args = [
                f"text='{escaped_corner}'",
                f"x=w-tw-{CORNER_PADDING_X}",
                f"y={CORNER_PADDING_Y}",
                f"fontsize={CORNER_FONTSIZE}",
                f"fontcolor={CORNER_FONTCOLOR}",
                "box=1",
                f"boxcolor={CORNER_BOXCOLOR}",
                f"boxborderw={max(1, CORNER_BOXBORDER_WIDTH)}",
                f"fontfile={fontfile_path}",
            ]
            draw_filters.append("drawtext=" + ":".join(corner_args))

        if not draw_filters:
            raise ValueError("有効な字幕フィルターが構築できませんでした。")

        return ",".join(draw_filters)

    def _split_text_for_timing(self, text: str) -> tuple[str, str]:
        """テキストを前半と後半に分割する（25〜40文字の範囲で句読点を優先）"""
        if len(text) <= MAX_CHARS_PER_LINE:
            # 短いテキストの場合は前半のみ表示
            return text, ""

        # 25文字以降で最初に見つかる句読点で分割
        for i in range(MIN_CHARS_PER_LINE, min(len(text), MAX_CHARS_PER_LINE + 10)):
            if text[i] in ["。", "、", "！", "？"]:
                first_part = text[: i + 1].strip()
                second_part = text[i + 1 :].strip()
                if second_part:  # 後半にもテキストがある場合のみ分割
                    return first_part, second_part

        # 句読点が見つからない場合は35文字で強制分割
        if len(text) > 35:
            # より良い分割点を探す（スペースや助詞の後）
            split_chars = ["の", "が", "を", "に", "は", "で", "と", " "]
            for i in range(30, min(len(text), 40)):
                if text[i] in split_chars:
                    first_part = text[: i + 1].strip()
                    second_part = text[i + 1 :].strip()
                    if second_part:
                        return first_part, second_part

            # どうしても見つからない場合は35文字で強制分割
            first_part = text[:35].strip()
            second_part = text[35:].strip()
            return first_part, second_part

        return text, ""

    def _wrap_text(self, text: str, max_chars_per_line: int) -> str:
        """テキストを25〜40文字の範囲で句読点を優先して改行する"""
        if len(text) <= max_chars_per_line:
            return text

        # 25文字以降で最初に見つかる句読点で改行
        for i in range(MIN_CHARS_PER_LINE, min(len(text), max_chars_per_line + 5)):
            if text[i] in ["。", "、", "！", "？"]:
                return text[: i + 1] + "\n" + text[i + 1 :]

        # 句読点が見つからない場合は40文字で強制改行
        if len(text) > max_chars_per_line:
            return text[:max_chars_per_line] + "\n" + text[max_chars_per_line:]

        return text

    def _run_ffmpeg(self, input_path: Path, output_path: Path, vf_filter: str):
        """FFmpegを実行して動画を編集"""
        ffmpeg_cmd = [
            "ffmpeg",
            "-y",  # 上書き許可
            "-i",
            str(input_path),
            "-vf",
            vf_filter,
            "-c:a",
            "copy",  # 音声はそのまま
            str(output_path),
        ]

        try:
            subprocess.run(ffmpeg_cmd, check=True, capture_output=True)
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f"FFmpegによる動画編集に失敗しました: {exc}") from exc


def edit_videos_for_job(job_id: str, analysis_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    指定されたジョブIDの動画編集を実行する

    Args:
        job_id (str): ジョブID
        analysis_data (Dict[str, Any]): AI解析結果データ

    Returns:
        Dict[str, Any]: 編集結果
    """
    editor = VideoEditor()
    return editor.edit_all_videos(job_id, analysis_data)


if __name__ == "__main__":
    job_id = sys.argv[1]

    # ログ設定
    logging.basicConfig(level=logging.INFO)

    # job_id に対応する analysis_data を取得する
    BUCKET_NAME = "future-run-bucket-cloud-storage"
    OBJECT_KEY = f"data/{job_id}/important_points.json"
    storage_client, bucket = get_gcs_client_and_bucket()
    blob = bucket.blob(OBJECT_KEY)
    if not blob.exists():
        logger.error(
            f"重要ポイントデータが見つかりません: gs://{BUCKET_NAME}/{OBJECT_KEY}"
        )
        sys.exit(1)

    try:
        analysis_data = json.loads(blob.download_as_text(encoding="utf-8"))
        result = edit_videos_for_job(job_id, analysis_data)
        print(f"動画編集完了: {json.dumps(result, ensure_ascii=False, indent=2)}")
    except Exception as e:
        logger.error(f"動画編集エラー: {e}")
        sys.exit(1)
