"""
トレーニングデータ解析機能
"""

import google.generativeai as genai
import json
import os
import logging
from google.auth import default
from google.oauth2 import service_account

from utils import load_llm_settings

logger = logging.getLogger(__name__)


def analyze_training_data_from_csv(csv_content: str) -> dict:
    """CSVコンテンツからトレーニングデータを解析するAIエージェント

    Args:
        csv_content (str): CSVファイルの内容

    Returns:
        dict: 解析結果のJSON
    """

    # Generative AI APIの認証を設定
    try:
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
    func_settings = llm_settings["func_settings"]["training_analysis"]
    model_name = func_settings["model"]
    temperature = func_settings["temperature"]
    max_output_tokens = func_settings["max_output_tokens"]

    # プロンプトファイルの読み込み
    sys_prompt_path = os.path.join(
        os.path.dirname(__file__), "sys_prompt", "training_analysis.txt"
    )
    user_prompt_path = os.path.join(
        os.path.dirname(__file__), "user_prompt", "training_analysis.txt"
    )

    with open(sys_prompt_path, "r", encoding="utf-8") as f:
        sys_prompt = f.read()
    with open(user_prompt_path, "r", encoding="utf-8") as f:
        user_prompt = f.read()

    try:
        model = genai.GenerativeModel(
            model_name=model_name, system_instruction=sys_prompt
        )

        # ユーザープロンプトにCSVデータを追加
        full_user_prompt = f"{user_prompt}\n\n{csv_content}"

        # Generate content
        response = model.generate_content(
            full_user_prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                response_mime_type="application/json",
            ),
        )

        # レスポンス検証
        if not response.text:
            raise ValueError("トレーニングデータ解析AI: レスポンスが空です。")
        if not isinstance(response.text, str):
            raise TypeError(
                f"トレーニングデータ解析AI: レスポンスの型が不正です: {type(response.text)}"
            )

        # JSONとしてパース
        try:
            data = json.loads(response.text)
            return data
        except json.JSONDecodeError as e:
            # responseフィールドがある場合の処理
            try:
                res = json.loads(response.text)
                data = json.loads(res["response"])
                return data
            except Exception:
                raise RuntimeError(
                    f"トレーニングデータ解析AI:[JSONデコード失敗] {response.text}\n{e}"
                )

    except Exception as e:
        logger.error(f"トレーニングデータ解析でエラーが発生しました: {e}")
        raise


def analyze_training_data_from_file(csv_file_path: str) -> dict:
    """CSVファイルからトレーニングデータを解析する

    Args:
        csv_file_path (str): CSVファイルのパス

    Returns:
        dict: 解析結果
    """
    try:
        with open(csv_file_path, "r", encoding="utf-8") as f:
            csv_content = f.read()
        return analyze_training_data_from_csv(csv_content)
    except Exception as e:
        logger.error(f"CSVファイルの読み込みでエラーが発生しました: {e}")
        raise


if __name__ == "__main__":
    # テスト用のサンプルCSV
    sample_csv = """アクティビティタイプ,日付,お気に入り,タイトル,距離,カロリー,タイム,平均心拍数,最大心拍数,有酸素トレーニング効果,平均ピッチ,最高ピッチ,平均ペース,最高ペース,総上昇量,総下降量,平均歩幅,平均上下動比,平均上下動,平均接地時間,勾配調整後のペース（GAP）平均,Normalized Power® (NP®),Training Stress Score®,平均パワー,最大パワー,ステップ,最低気温,減圧,ベストラップタイム,ラップ数,最高気温,移動時間,経過時間,最低高度,最高高度
ラン,2025-09-17 06:05:40,FALSE,港南区 ラン,4.01,239,00:21:57,150,172,3.0,169,236,5:29,4:26,11,22,1.08,8.8,9.4,259,5:31,244,0.0,243,341,3704,--,いいえ,00:00:02.4,5,--,00:21:53,00:23:06,14,25
ラン,2025-09-16 06:30:57,FALSE,港南区 ラン,4.02,254,00:22:16,154,172,3.2,169,181,5:33,4:34,8,12,1.07,8.8,9.4,260,5:29,244,0.0,242,319,3764,--,いいえ,00:00:03.7,5,--,00:22:07,00:22:18,17,27"""

    try:
        result = analyze_training_data_from_csv(sample_csv)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except Exception as e:
        print(f"エラー: {e}")
