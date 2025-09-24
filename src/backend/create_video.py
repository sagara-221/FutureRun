"""
Veo3 Fast を使用した動画生成処理
"""

import json
import time
import logging
import base64
import os
from typing import Dict, Any
import requests
import requests.adapters
from urllib3.util.retry import Retry
import sys
from google.cloud import storage
from google.auth import default
from google.oauth2 import service_account
import google.auth.transport.requests
from dotenv import load_dotenv

# 環境変数を読み込み
load_dotenv()

# ロギング設定
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class VideoGenerator:
    """Veo3 Fastを使用した動画生成クラス"""

    def __init__(self):
        # 設定を読み込み
        self.project_id = os.getenv("GCP_PROJECT_ID")
        self.location = os.getenv("GCP_LOCATION")
        self.bucket_name = os.getenv("GCS_BUCKET_NAME")
        self.veo3_config = self.load_veo3_config()
        self.model_id = self.veo3_config["model_config"]["model_id"]

        # Google Cloud Storage クライアント初期化
        self.storage_client = storage.Client()

        # 動画生成用の認証情報を初期化（デフォルト認証を優先）
        self.credentials = self._initialize_credentials()

    def _initialize_credentials(self):
        """動画生成用の認証情報を初期化（Cloud Run最適化）"""
        try:
            # 必要なスコープを明示的に指定（Generative AI API対応）
            scopes = [
                "https://www.googleapis.com/auth/cloud-platform",
                "https://www.googleapis.com/auth/generative-language.retriever",
                "https://www.googleapis.com/auth/generative-language",
            ]

            # Cloud Run環境での認証を優先
            if os.getenv("DOCKER_ENV") or os.getenv("K_SERVICE"):
                try:
                    # Cloud Run環境ではデフォルト認証（メタデータサーバー）を使用
                    credentials, project = default(scopes=scopes)
                    logger.info(
                        f"Cloud Run メタデータサーバー認証を使用: project={project}"
                    )
                    return credentials
                except Exception as cloud_run_error:
                    logger.warning(f"Cloud Run認証に失敗: {cloud_run_error}")

            # ローカル開発環境: サービスアカウントキーファイルを使用
            if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
                try:
                    credentials = service_account.Credentials.from_service_account_file(
                        os.environ["GOOGLE_APPLICATION_CREDENTIALS"], scopes=scopes
                    )
                    logger.info("ローカル開発: サービスアカウント認証を使用")
                    return credentials
                except Exception as sa_error:
                    logger.warning(f"サービスアカウント認証に失敗: {sa_error}")

            # フォールバック: デフォルト認証
            try:
                credentials, project = default(scopes=scopes)
                logger.info(f"フォールバック: デフォルト認証を使用: project={project}")
                return credentials
            except Exception as default_error:
                logger.error(f"すべての認証方式が失敗: {default_error}")
                raise Exception(
                    "Google Cloud認証に失敗しました。Cloud Runのサービスアカウント設定を確認してください。"
                )

        except Exception as e:
            logger.error(f"認証の初期化に失敗: {e}")
            raise

    def load_veo3_config(self) -> Dict[str, Any]:
        """Veo3設定ファイルを読み込み"""
        try:
            config_path = os.getenv("VEO3_CONFIG_PATH", "conf/veo3_config.json")
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            logger.info(f"Successfully loaded Veo3 config from {config_path}")
            return config
        except Exception as e:
            logger.error(f"Failed to load Veo3 config: {e}")
            raise e

    def get_access_token(self) -> str:
        """Google Cloud のアクセストークンを取得（簡素化版）"""
        try:
            # リクエストオブジェクトを作成
            auth_req = google.auth.transport.requests.Request()

            # 認証情報が有効でない場合は再取得
            if not self.credentials.valid:
                self.credentials.refresh(auth_req)

            # アクセストークンを取得
            if hasattr(self.credentials, "token") and self.credentials.token:
                logger.info("アクセストークンを正常に取得")
                return self.credentials.token

            raise Exception("アクセストークンが取得できません")

        except Exception as e:
            logger.error(f"認証エラー: {e}")
            raise Exception(f"アクセストークンの取得に失敗: {e}")

    def load_important_points(self, job_id: str) -> Dict[str, Any]:
        """Cloud Storage から AI解析結果ファイルを取得"""
        try:
            bucket = self.storage_client.bucket(self.bucket_name)
            # 環境変数からパステンプレートを取得
            path_template = os.getenv("IMPORTANT_POINTS_PATH")
            if not path_template:
                raise ValueError("IMPORTANT_POINTS_PATH環境変数が設定されていません")

            blob_path = path_template.format(job_id=job_id)
            blob = bucket.blob(blob_path)

            if not blob.exists():
                raise FileNotFoundError(f"Important points file not found: {blob_path}")

            content = blob.download_as_text()
            important_points = json.loads(content)

            logger.info(f"Successfully loaded important points from {blob_path}")
            return important_points

        except Exception as e:
            logger.error(f"Failed to load important points: {e}")
            raise

    def generate_video_request(self, prompt: str) -> Dict[str, Any]:
        """Veo3 Fast用のリクエストペイロードを生成"""
        model_config = self.veo3_config["model_config"]

        # エンドポイント構築
        endpoint_pattern = os.getenv("VEO3_ENDPOINT_PATTERN")
        endpoint = endpoint_pattern.format(
            project_id=self.project_id, location=self.location, model_id=self.model_id
        )

        return {
            "endpoint": endpoint,
            "instances": [{"prompt": prompt}],
            "parameters": model_config["parameters"],
        }

    def _build_api_url(self, endpoint_type: str) -> str:
        """API URLを構築する共通メソッド"""
        base_url_template = os.getenv("VEO3_API_BASE_URL")
        if not base_url_template:
            raise ValueError("VEO3_API_BASE_URL環境変数が設定されていません")

        base_url = base_url_template.format(location=self.location)
        api_version = os.getenv("VEO3_API_VERSION")
        if not api_version:
            raise ValueError("VEO3_API_VERSION環境変数が設定されていません")

        endpoint_pattern = os.getenv(endpoint_type)
        if not endpoint_pattern:
            raise ValueError(f"{endpoint_type}環境変数が設定されていません")

        endpoint = endpoint_pattern.format(
            project_id=self.project_id,
            location=self.location,
            model_id=self.model_id,
        )
        return f"{base_url}/{api_version}/{endpoint}"

    def submit_video_generation(
        self, request_payload: Dict[str, Any], max_retries: int = 3
    ) -> str:
        """動画生成リクエストを送信してオペレーションIDを取得（SSL接続エラーに対応した再試行機能付き）"""
        last_error = None

        for attempt in range(max_retries):
            try:
                logger.info(f"Video generation attempt {attempt + 1}/{max_retries}")
                access_token = self.get_access_token()
                url = self._build_api_url("VEO3_PREDICT_LONG_RUNNING_ENDPOINT")

                headers = {
                    "Content-Type": os.getenv("API_CONTENT_TYPE"),
                    "Authorization": f"Bearer {access_token}",
                }

                logger.info(f"Submitting video generation request to: {url}")
                logger.debug(
                    f"Request payload: {json.dumps(request_payload, indent=2)}"
                )

                # より強固な接続設定（SSL問題対応）
                session = requests.Session()

                # SSL接続の問題を回避するためのアダプター設定
                import urllib3
                from requests.adapters import HTTPAdapter
                from urllib3.util.retry import Retry

                # SSL警告を抑制
                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

                # 再試行戦略を定義
                retry_strategy = Retry(
                    total=3,
                    backoff_factor=2,
                    status_forcelist=[429, 500, 502, 503, 504],
                    allowed_methods=["POST"],
                    raise_on_status=False,
                )

                adapter = HTTPAdapter(
                    max_retries=retry_strategy, pool_connections=1, pool_maxsize=1
                )

                session.mount("https://", adapter)
                session.mount("http://", adapter)

                response = session.post(
                    url,
                    headers=headers,
                    json=request_payload,
                    timeout=(60, 600),  # 接続タイムアウトと読み取りタイムアウトを延長
                    verify=True,  # SSL証明書の検証を有効化
                )

                # レスポンスの詳細をログ出力
                logger.info(f"Response status: {response.status_code}")
                if response.status_code != 200:
                    logger.error(f"Response headers: {dict(response.headers)}")
                    logger.error(f"Response body: {response.text}")

                response.raise_for_status()

                response_json = response.json()
                operation_name = response_json.get("name", "")

                if not operation_name:
                    logger.error(f"No operation name in response: {response_json}")
                    raise ValueError("API response did not contain operation name")

                logger.info(
                    f"Video generation submitted successfully. Operation: {operation_name}"
                )
                return operation_name

            except (
                requests.exceptions.SSLError,
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
            ) as e:
                last_error = e
                logger.warning(f"Connection error on attempt {attempt + 1}: {e}")
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 5  # 5秒、10秒、15秒...
                    logger.info(f"Retrying in {wait_time} seconds...")
                    time.sleep(wait_time)
                    continue
                else:
                    logger.error(f"All retry attempts failed. Last error: {e}")
                    raise

            except requests.exceptions.HTTPError as e:
                logger.error(f"HTTP error during video generation submission: {e}")
                if hasattr(e, "response") and e.response is not None:
                    try:
                        error_detail = e.response.json()
                        logger.error(
                            f"API error details: {json.dumps(error_detail, indent=2)}"
                        )
                    except:
                        logger.error(f"Response text: {e.response.text}")
                raise
            except Exception as e:
                logger.error(f"Failed to submit video generation: {e}")
                raise

    def check_operation_status(
        self, operation_name: str, max_retries: int = 3
    ) -> Dict[str, Any]:
        """オペレーションの状態を確認（SSL接続エラーに対応した再試行機能付き）"""
        last_error = None

        for attempt in range(max_retries):
            try:
                logger.info(
                    f"Operation status check attempt {attempt + 1}/{max_retries}"
                )
                access_token = self.get_access_token()
                url = self._build_api_url("VEO3_FETCH_PREDICT_ENDPOINT")

                headers = {
                    "Content-Type": os.getenv("API_CONTENT_TYPE"),
                    "Authorization": f"Bearer {access_token}",
                }

                # より強固な接続設定
                session = requests.Session()
                session.mount(
                    "https://",
                    requests.adapters.HTTPAdapter(
                        max_retries=Retry(
                            total=2,
                            backoff_factor=1,
                            status_forcelist=[500, 502, 503, 504],
                            allowed_methods=["POST"],
                        )
                    ),
                )

                response = session.post(
                    url,
                    headers=headers,
                    json={"operationName": operation_name},
                    timeout=(30, 60),  # (connection timeout, read timeout)
                )

                # レスポンスの詳細をログ出力
                if response.status_code != 200:
                    logger.error(f"Status check failed. Status: {response.status_code}")
                    logger.error(f"Response: {response.text}")

                response.raise_for_status()
                return response.json()

            except (
                requests.exceptions.SSLError,
                requests.exceptions.ConnectionError,
                requests.exceptions.Timeout,
            ) as e:
                last_error = e
                logger.warning(
                    f"Connection error on status check attempt {attempt + 1}: {e}"
                )
                if attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 3  # 3秒、6秒、9秒...
                    logger.info(f"Retrying status check in {wait_time} seconds...")
                    time.sleep(wait_time)
                    continue
                else:
                    logger.error(
                        f"All status check retry attempts failed. Last error: {e}"
                    )
                    raise

            except requests.exceptions.HTTPError as e:
                logger.error(f"HTTP error during operation status check: {e}")
                if hasattr(e, "response") and e.response is not None:
                    try:
                        error_detail = e.response.json()
                        logger.error(
                            f"Status check error details: {json.dumps(error_detail, indent=2)}"
                        )
                    except:
                        logger.error(f"Response text: {e.response.text}")
                raise
            except Exception as e:
                logger.error(f"Failed to check operation status: {e}")
                raise

    def wait_for_completion(
        self, operation_name: str, max_wait_time: int = None
    ) -> Dict[str, Any]:
        """動画生成の完了を待機（簡素化版）"""
        # 設定ファイルから待機時間を取得
        api_config = self.veo3_config["api_config"]
        if max_wait_time is None:
            max_wait_time = api_config["max_wait_time"]
        poll_interval = api_config["poll_interval"]

        start_time = time.time()

        while time.time() - start_time < max_wait_time:
            try:
                status = self.check_operation_status(operation_name)

                if status.get("done", False):
                    logger.info("動画生成完了")
                    return status

                logger.info("動画生成中...")
                time.sleep(poll_interval)

            except Exception as e:
                logger.error(f"動画生成ステータス確認エラー: {e}")
                # エラーが発生したら処理を停止（再試行しない）
                raise Exception(f"動画生成の監視に失敗: {e}")

        raise TimeoutError(f"動画生成がタイムアウト: {max_wait_time}秒")

    def save_video_data(self, video_data: bytes, job_id: str, point_id: str) -> str:
        """動画データをCloud Storageに保存"""
        try:
            path_template = os.getenv("RAW_VIDEO_PATH")
            if not path_template:
                raise ValueError("RAW_VIDEO_PATH環境変数が設定されていません")

            blob_path = path_template.format(job_id=job_id, point_id=point_id)

            bucket = self.storage_client.bucket(self.bucket_name)
            blob = bucket.blob(blob_path)
            blob.upload_from_string(video_data, content_type="video/mp4")

            logger.info(f"Video saved: {blob_path}")
            return blob_path

        except Exception as e:
            logger.error(f"Failed to save video: {e}")
            raise

    def extract_video_data_from_response(self, result: Dict[str, Any]) -> bytes:
        """レスポンスからBase64動画データを抽出"""
        try:
            videos = result["response"]["videos"]
            base64_data = videos[0]["bytesBase64Encoded"]
            return base64.b64decode(base64_data)

        except KeyError as e:
            logger.error(f"Expected field not found in API response: {e}")
            raise ValueError(f"Invalid API response structure: missing {e}")
        except Exception as e:
            logger.error(f"Failed to extract video data: {e}")
            raise

    def generate_video(self, prompt: str, job_id: str, point_id: str) -> str:
        """テキストプロンプトから動画を生成してCloud Storageに保存"""
        try:
            # リクエストペイロード作成
            request_payload = self.generate_video_request(prompt)

            # 動画生成リクエスト送信
            operation_name = self.submit_video_generation(request_payload)

            # 完了待機
            result = self.wait_for_completion(operation_name)

            # Base64動画データを抽出
            video_data = self.extract_video_data_from_response(result)

            # Base64データを直接保存
            saved_path = self.save_video_data(video_data, job_id, point_id)
            logger.info(f"Successfully generated video for {point_id}")
            return saved_path

        except Exception as e:
            logger.error(f"Failed to generate video for {point_id}: {e}")
            raise

    def create_detailed_prompt(self, point_data: Dict[str, Any]) -> str:
        """地点情報から動画生成プロンプトを作成（外部ファイルから読み込み）"""
        try:
            # プロンプトテンプレートファイルのパス
            prompt_file_path = os.path.join(
                os.path.dirname(__file__), "user_prompt", "create_video.txt"
            )

            # ファイルからプロンプトテンプレートを読み込み
            with open(prompt_file_path, "r", encoding="utf-8") as f:
                prompt_template = f.read()

            # 地点データから情報を抽出
            km = point_data.get("kilometer", "不明")
            location = point_data.get("location", "不明な場所")
            advice = point_data.get("advice", "ペースを維持してください")

            # 気象条件の情報を抽出
            temperature = point_data.get("temperature", None)
            apparent_temperature = point_data.get("apparent_temperature", None)
            humidity = point_data.get("humidity", None)
            wind_strength = point_data.get("wind_strength", None)
            wind_direction = point_data.get("wind_direction", None)

            # 標高差情報を抽出
            elevation_change = point_data.get("elevation_change", None)
            # 周辺環境情報を抽出
            surroundings = point_data.get("surroundings", None)

            # テンプレートに値を置換
            prompt = prompt_template.format(
                km=km,
                location=location,
                advice=advice,
                temperature=temperature,
                apparent_temperature=apparent_temperature,
                humidity=humidity,
                wind_strength=wind_strength,
                wind_direction=wind_direction,
                elevation_change=elevation_change,
                surroundings=surroundings,
            )

            return prompt.strip()

        except FileNotFoundError:
            logger.error(f"プロンプトファイルが見つかりません: {prompt_file_path}")
            raise
        except Exception as e:
            logger.error(f"プロンプト生成エラー: {e}")
            raise

    def generate_single_video(
        self, job_id: str, point_id: str, point_data: Dict[str, Any]
    ) -> tuple[str, str]:
        """単一動画生成（失敗時は例外を投げて処理停止）"""
        logger.info(f"動画生成開始: {point_id}")

        # 詳細なプロンプト生成
        prompt = self.create_detailed_prompt(point_data)
        logger.info(f"プロンプト生成完了: {point_id}, prompt: {prompt}")

        # 動画生成（失敗したらそのまま例外を投げる）
        saved_path = self.generate_video(prompt, job_id, point_id)
        logger.info(f"動画生成成功: {point_id}")
        return point_id, saved_path

    def generate_videos_for_job(self, job_id: str) -> Dict[str, str]:
        """ジョブIDに対して全重要地点の動画を生成（失敗時継続版）"""
        try:
            # AI解析結果を読み込み
            important_points = self.load_important_points(job_id)
            important_points = important_points.get("important_points", {})

            if not important_points:
                raise ValueError("重要地点データが見つかりません")

            generated_videos = {}
            failed_videos = []

            # シーケンシャル処理に変更（並列処理の複雑性を排除）
            for point_id, point_data in important_points.items():
                try:
                    logger.info(f"動画生成開始: {point_id}")
                    result_point_id, saved_path = self.generate_single_video(
                        job_id, point_id, point_data
                    )
                    generated_videos[result_point_id] = saved_path
                    logger.info(f"動画生成完了: {point_id}")
                except Exception as e:
                    logger.warning(f"動画生成失敗: {point_id}, error={e}")
                    failed_videos.append(point_id)
                    # 失敗しても次の動画生成を続行

            success_count = len(generated_videos)
            fail_count = len(failed_videos)

            logger.info(f"動画生成結果: 成功={success_count}, 失敗={fail_count}")

            if failed_videos:
                logger.warning(
                    f"失敗した動画生成 ({fail_count}/{success_count + fail_count}): {', '.join(failed_videos)}"
                )

            return generated_videos

        except Exception as e:
            logger.error(f"ジョブ {job_id} の動画生成処理でエラー: {e}")
            raise


def test_single_video_generation(prompt: str, output_filename: str = None):
    """サンプル用：テキストプロンプトから単一動画を生成する関数"""
    try:
        video_generator = VideoGenerator()
        test_job_id = "test_job"
        test_point_id = output_filename or "sample_video"

        logger.info(f"Testing video generation with prompt: {prompt}")
        saved_path = video_generator.generate_video(prompt, test_job_id, test_point_id)

        print(f"✅ Video generated: {saved_path}")
        print(f"🔗 GCS Path: gs://{video_generator.bucket_name}/{saved_path}")
        return saved_path

    except Exception as e:
        logger.error(f"Test failed: {e}")
        raise


def test_detailed_prompt_generation():
    """詳細プロンプト生成のテスト関数"""
    try:
        video_generator = VideoGenerator()

        # サンプルデータからテスト用の地点データを作成
        test_point_data = {
            "kilometer": 10,
            "location": "Tower Bridge",
            "temperature": 16,
            "apparent_temperature": 15,
            "humidity": 55,
            "wind_strength": 4,
            "wind_direction": "E",
            "surroundings": "Iconic landmark, high crowd density",
            "advice": "Watch for uneven surfaces",
        }

        # 詳細プロンプトを生成
        detailed_prompt = video_generator.create_detailed_prompt(test_point_data)

        print("=== 生成された詳細プロンプト ===")
        print(detailed_prompt)
        print("\n=== 動画生成テスト ===")

        # 実際に動画生成
        saved_path = video_generator.generate_video(
            detailed_prompt, "test_job", "detailed_test"
        )

        print(f"✅ Detailed video generated: {saved_path}")
        print(f"🔗 GCS Path: gs://{video_generator.bucket_name}/{saved_path}")
        return saved_path

    except Exception as e:
        logger.error(f"Detailed test failed: {e}")
        raise


def main(job_id: str):
    """メイン処理"""
    try:
        video_generator = VideoGenerator()
        result = video_generator.generate_videos_for_job(job_id)

        print(f"Successfully generated videos for job {job_id}:")
        for point_id, path in result.items():
            print(f"  {point_id}: {path}")

        return result

    except Exception as e:
        logger.error(f"Video generation failed: {e}")
        raise


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python create_video.py <job_id>")
        print("  python create_video.py --test-single <prompt> [output_filename]")
        print("  python create_video.py --test-detailed")
        sys.exit(1)

    if sys.argv[1] == "--test-single":
        if len(sys.argv) < 3:
            print("Error: Prompt is required for --test-single")
            print(
                "Usage: python create_video.py --test-single <prompt> [output_filename]"
            )
            sys.exit(1)

        prompt = sys.argv[2]
        output_filename = sys.argv[3] if len(sys.argv) > 3 else None
        test_single_video_generation(prompt, output_filename)

    elif sys.argv[1] == "--test-detailed":
        test_detailed_prompt_generation()

    else:
        main(sys.argv[1])
