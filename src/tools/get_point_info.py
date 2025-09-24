#!/usr/bin/env python3
"""
LLMを利用して各地点の風景、ランドマーク、コースの特徴を取得するスクリプト
VertexAI (Gemini) を使用してAPIキー不要で実現
"""

import json
import os
import sys
import argparse
import time
from typing import Optional
import google.generativeai as genai
import google.auth
from google.oauth2 import service_account

# プロジェクトルートのパスを追加
sys.path.append(os.path.join(os.path.dirname(__file__), "..", ".."))


def setup_vertex_ai() -> genai.GenerativeModel:
    """
    VertexAIの設定（サービスアカウントキーを使用）

    Returns:
        設定済みのGenerativeModelインスタンス
    """
    # 認証情報を設定
    # GOOGLE_APPLICATION_CREDENTIALS 環境変数が設定されている場合はそれを使用
    # 設定されていない場合は、デフォルト認証（例: gcloud CLI、Cloud Runのメタデータサーバー）を使用
    if os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
        credentials = service_account.Credentials.from_service_account_file(
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"]
        )
        genai.configure(credentials=credentials)
    else:
        # デフォルト認証を使用 (Cloud Runなどの環境で推奨)
        credentials, project = google.auth.default(
            scopes=["https://www.googleapis.com/auth/cloud-platform"]
        )
        genai.configure(credentials=credentials)

    # モデルを初期化（システムプロンプトも設定）
    system_prompt = "あなたはマラソンコースの詳細を説明する専門家です。簡潔で実用的な情報を提供してください。緯度経度などの情報は不要です。"
    model = genai.GenerativeModel("gemini-2.5-flash", system_instruction=system_prompt)
    return model


def get_location_description(
    model: genai.GenerativeModel,
    distance_km: float,
    latitude: float,
    longitude: float,
    elevation: float,
    race_name: str,
) -> str:
    """
    地点の詳細情報を生成

    Args:
        model: GenerativeModelインスタンス
        distance_km: 距離（km）
        latitude: 緯度
        longitude: 経度
        elevation: 標高
        race_name: レース名

    Returns:
        生成された詳細説明（100文字程度）
    """

    prompt = f"""
    {race_name}のコースの{distance_km}km地点の特徴を教えてください。
    具体的には緯度：{latitude}、経度：{longitude}の地点です。
    100文字以内で説明してください。
    具体的なランドマークや風景(左に〇〇、右に△△など)やコースの特徴を含めてください。
    """

    try:
        response = model.generate_content(
            prompt,
            generation_config=genai.types.GenerationConfig(
                temperature=0.1,
                top_p=0.5,
                max_output_tokens=8192,
            ),
        )
        print(response.text)

        description = response.text.strip()
        return description

    except Exception as e:
        print(f"警告: {distance_km}km地点の説明生成に失敗: {e}")
        return f"{distance_km}km地点 - 標高{elevation}m"


def process_single_race(
    model: genai.GenerativeModel, race_data: dict, race_id: str
) -> int:
    """
    単一のレースの地点説明を生成

    Args:
        model: GenerativeModelインスタンス
        race_data: レースデータ全体
        race_id: 処理対象のレースID

    Returns:
        処理した地点数
    """
    if race_id not in race_data:
        print(f"⚠️ レースID '{race_id}' が見つかりません")
        return 0

    race_info = race_data[race_id]
    course_points = race_info.get("course_points", [])

    if not course_points:
        print(f"⚠️ {race_id} にコースポイントが見つかりません")
        return 0

    print(f"🏃 {race_info.get('race_name', race_id)} の地点情報を生成中...")
    print(f"📍 処理対象: {len(course_points)} 地点")

    processed_count = 0

    # 各地点の説明を生成
    for i, point in enumerate(course_points):
        try:
            distance_km = point["distance_km"]
            latitude = point["latitude"]
            longitude = point["longitude"]
            elevation = point["elevation"]
            race_name = race_info.get("race_name", race_id)

            print(f"  📍 {distance_km}km地点を処理中... ({i+1}/{len(course_points)})")

            # 詳細説明を生成
            new_description = get_location_description(
                model,
                distance_km,
                latitude,
                longitude,
                elevation,
                race_name,
            )
            print(f"    ✍️ 生成された説明: {new_description}")

            # 説明を更新
            point["description"] = new_description
            processed_count += 1

            # API制限を考慮して少し待機
            if i % 10 == 9:  # 10件ごとに少し長めの待機
                time.sleep(2)
            else:
                time.sleep(0.5)

        except Exception as e:
            print(f"❌ {point.get('distance_km', 'unknown')}km地点の処理に失敗: {e}")
            continue

    print(
        f"✅ {race_info.get('race_name', race_id)}: {processed_count} 地点の説明を生成しました"
    )
    return processed_count


def process_race_master(
    input_file: str, output_file: str, race_id: Optional[str] = None
):
    """
    race_master.jsonを処理して地点説明を生成

    Args:
        input_file: 入力ファイルパス
        output_file: 出力ファイルパス
        race_id: 処理対象のレースID（Noneの場合は全レースを処理）
    """

    # VertexAIを設定
    print("🔧 VertexAIを設定中...")
    model = setup_vertex_ai()

    # 入力ファイルを読み込み
    print(f"📂 {input_file} を読み込み中...")
    with open(input_file, "r", encoding="utf-8") as f:
        race_data = json.load(f)

    if not race_data:
        print("⚠️ レースデータが見つかりません")
        return

    total_processed = 0

    if race_id:
        # 特定のレースのみを処理
        total_processed = process_single_race(model, race_data, race_id)
    else:
        # 全レースを処理
        race_ids = list(race_data.keys())
        print(f"🎯 全レース一括処理モード: {len(race_ids)} レースを処理します")
        print(f"📋 対象レース: {', '.join(race_ids)}")

        for idx, current_race_id in enumerate(race_ids, 1):
            print(f"\n━━━ レース {idx}/{len(race_ids)}: {current_race_id} ━━━")
            processed_count = process_single_race(model, race_data, current_race_id)
            total_processed += processed_count

            # レース間で少し長めの待機
            if idx < len(race_ids):
                print("⏰ 次のレース処理まで少し待機...")
                time.sleep(5)

    # 結果を保存
    print(f"\n💾 結果を {output_file} に保存中...")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(race_data, f, ensure_ascii=False, indent=2)

    if race_id:
        print(f"🎉 完了: {total_processed} 地点の説明を生成しました")
    else:
        print(f"🎉 全レース処理完了: 合計 {total_processed} 地点の説明を生成しました")


def main():
    """メイン処理"""
    parser = argparse.ArgumentParser(
        description="VertexAIを使用して各地点の詳細説明を生成します"
    )
    parser.add_argument(
        "--input",
        default="race_master.json",
        help="入力JSONファイルのパス (デフォルト: race_master.json)",
    )
    parser.add_argument(
        "--output", help="出力JSONファイルのパス (指定しない場合は入力ファイルを上書き)"
    )
    parser.add_argument(
        "--race-id", help="処理対象のレースID（指定しない場合は全レースを処理）"
    )
    parser.add_argument(
        "--all-races",
        action="store_true",
        help="すべてのレースを処理する（--race-idより優先）",
    )
    parser.add_argument(
        "--list-races", action="store_true", help="利用可能なレースIDを表示して終了"
    )
    parser.add_argument(
        "--force", action="store_true", help="確認プロンプトをスキップして強制実行"
    )

    args = parser.parse_args()

    try:
        # レース一覧表示オプション
        if args.list_races:
            with open(args.input, "r", encoding="utf-8") as f:
                race_data = json.load(f)

            print("📋 利用可能なレースID:")
            for race_id, race_info in race_data.items():
                race_name = race_info.get("race_name", "名前なし")
                points_count = len(race_info.get("course_points", []))
                print(f"  🏃 {race_id}: {race_name} ({points_count} 地点)")
            return

        output_path = args.output or args.input

        # 全レース処理またはレースIDが指定されていない場合
        if args.all_races or not args.race_id:
            print("🎯 全レース一括処理モードで実行します")
            print("⚠️  注意: この処理には時間がかかる場合があります")

            # 確認プロンプト（--forceオプションでスキップ可能）
            if not args.force:
                confirm = input("反復処理を続行しますか? (y/n): ")
                if confirm.lower() not in ["y", "yes", "はい"]:
                    print("❌ 処理を中止しました")
                    return

            process_race_master(args.input, output_path, None)
        else:
            # 特定のレースのみ処理
            process_race_master(args.input, output_path, args.race_id)

        print(f"🎉 処理完了! 詳細説明が生成されました: {output_path}")

    except Exception as e:
        print(f"❌ エラーが発生しました: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
