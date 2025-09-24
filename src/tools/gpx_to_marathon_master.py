#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GPXファイルからマラソン大会のマスタデータを生成するツール

GPXファイルのトラックポイントデータを解析し、
1km間隔でのコースポイント情報を含む
race_master.json形式のマスタデータを生成する。

Usage:
    python gpx_to_marathon_master.py [options]

Example:
    python gpx_to_marathon_master.py --gpx-folder ./gpx --output race_master.json
    python gpx_to_marathon_master.py --gpx-file 東京マラソン.gpx --race-id tokyo_marathon_2025 --race-name "東京マラソン2025"
"""

import xml.etree.ElementTree as ET
import json
import math
import argparse
import os
import glob
from datetime import datetime
from typing import List, Dict, Tuple, Optional


class GPXParser:
    """GPXファイルを解析してコース情報を抽出するクラス"""

    def __init__(self, gpx_file_path: str):
        self.gpx_file_path = gpx_file_path
        self.track_points = []

    def parse_gpx(self) -> List[Dict]:
        """GPXファイルを解析してトラックポイントを抽出"""
        try:
            tree = ET.parse(self.gpx_file_path)
            root = tree.getroot()

            # GPXの名前空間を定義
            ns = {"gpx": "http://www.topografix.com/GPX/1/1"}

            # トラックポイントを取得
            track_points = []
            for trkpt in root.findall(".//gpx:trkpt", ns):
                lat = float(trkpt.get("lat"))
                lon = float(trkpt.get("lon"))

                # 標高情報がある場合は取得
                ele_elem = trkpt.find("gpx:ele", ns)
                elevation = float(ele_elem.text) if ele_elem is not None else 0.0

                track_points.append(
                    {"latitude": lat, "longitude": lon, "elevation": elevation}
                )

            self.track_points = track_points
            return track_points

        except Exception as e:
            print(f"GPXファイルの解析でエラーが発生しました: {e}")
            return []

    def calculate_distance(
        self, lat1: float, lon1: float, lat2: float, lon2: float
    ) -> float:
        """2点間の距離をハーベルサイン公式で計算（km）"""
        R = 6371.0  # 地球の半径（km）

        lat1_rad = math.radians(lat1)
        lon1_rad = math.radians(lon1)
        lat2_rad = math.radians(lat2)
        lon2_rad = math.radians(lon2)

        dlat = lat2_rad - lat1_rad
        dlon = lon2_rad - lon1_rad

        a = (
            math.sin(dlat / 2) ** 2
            + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2
        )
        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
        distance = R * c

        return distance

    def calculate_cumulative_distances(self) -> List[float]:
        """累積距離を計算"""
        if not self.track_points:
            return []

        cumulative_distances = [0.0]
        total_distance = 0.0

        for i in range(1, len(self.track_points)):
            prev_point = self.track_points[i - 1]
            curr_point = self.track_points[i]

            segment_distance = self.calculate_distance(
                prev_point["latitude"],
                prev_point["longitude"],
                curr_point["latitude"],
                curr_point["longitude"],
            )

            total_distance += segment_distance
            cumulative_distances.append(total_distance)

        return cumulative_distances

    def generate_kilometer_points(self, interval_km: float = 1.0) -> List[Dict]:
        """指定された間隔でコースポイントを生成"""
        if not self.track_points:
            print("トラックポイントが見つかりません")
            return []

        cumulative_distances = self.calculate_cumulative_distances()
        kilometer_points = []

        # スタート地点（0km）
        start_point = self.track_points[0]
        kilometer_points.append(
            {
                "distance_km": 0.0,
                "description": "スタート地点",
                "latitude": start_point["latitude"],
                "longitude": start_point["longitude"],
                "elevation": start_point["elevation"],
                "elevation_change": 0.0,
                "aid": [],
            }
        )

        # 指定間隔で地点を補間
        current_km = interval_km
        max_distance = cumulative_distances[-1]

        while current_km <= max_distance:
            closest_idx = self._find_closest_distance_index(
                cumulative_distances, current_km
            )

            if closest_idx < len(self.track_points):
                point = self.track_points[closest_idx]

                # 前のポイントとの標高差を計算
                prev_elevation = (
                    kilometer_points[-1]["elevation"] if kilometer_points else 0.0
                )
                elevation_change = point["elevation"] - prev_elevation

                # エイドステーション情報を決定
                aid_items = self._determine_aid_items(current_km)

                # 地点の説明を生成
                description = self._generate_point_description(
                    current_km, elevation_change
                )

                kilometer_points.append(
                    {
                        "distance_km": round(current_km, 3),  # 小数点以下3桁まで記録
                        "description": description,
                        "latitude": point["latitude"],
                        "longitude": point["longitude"],
                        "elevation": point["elevation"],
                        "elevation_change": round(elevation_change, 1),
                        "aid": aid_items,
                    }
                )

            current_km += interval_km

        # ゴール地点（42.195km）
        if max_distance >= 42.0:
            goal_idx = self._find_closest_distance_index(cumulative_distances, 42.195)
            if goal_idx < len(self.track_points):
                goal_point = self.track_points[goal_idx]
                prev_elevation = (
                    kilometer_points[-1]["elevation"] if kilometer_points else 0.0
                )
                elevation_change = goal_point["elevation"] - prev_elevation

                kilometer_points.append(
                    {
                        "distance_km": 42.195,
                        "description": "ゴール地点",
                        "latitude": goal_point["latitude"],
                        "longitude": goal_point["longitude"],
                        "elevation": goal_point["elevation"],
                        "elevation_change": round(elevation_change, 1),
                        "aid": [],
                    }
                )

        return kilometer_points

    def _find_closest_distance_index(
        self, distances: List[float], target_distance: float
    ) -> int:
        """指定された距離に最も近いインデックスを見つける"""
        min_diff = float("inf")
        closest_idx = 0

        for i, distance in enumerate(distances):
            diff = abs(distance - target_distance)
            if diff < min_diff:
                min_diff = diff
                closest_idx = i

        return closest_idx

    def _determine_aid_items(self, distance_km: float) -> List[str]:
        """距離に応じてエイドステーションのアイテムを決定"""
        if distance_km % 5.0 == 0:  # 5km間隔
            return ["水", "スポーツドリンク", "スポンジ"]
        elif distance_km % 2.5 == 0:  # 2.5km間隔
            return ["水", "スポーツドリンク"]
        else:
            return []

    def _generate_point_description(
        self, distance_km: float, elevation_change: float
    ) -> str:
        """地点の説明を生成"""
        descriptions = []

        # 標高変化による説明
        if elevation_change > 10:
            descriptions.append(f"{round(elevation_change)}mの登りがある上り坂")
        elif elevation_change < -10:
            descriptions.append(f"{round(abs(elevation_change))}mの下りがある下り坂")
        elif elevation_change > 5:
            descriptions.append("緩やかな上り坂")
        elif elevation_change < -5:
            descriptions.append("緩やかな下り坂")
        else:
            descriptions.append("平坦な区間")

        # 特定の距離での一般的な注意点
        if distance_km == 30.0:
            descriptions.append("30kmの壁地点")
        elif distance_km == 35.0:
            descriptions.append("ラストスパート前の重要な地点")
        elif distance_km >= 40.0:
            descriptions.append("ゴール間近、最後の頑張りどころ")

        return "、".join(descriptions)


class MasterDataGenerator:
    """マラソン大会のマスタデータを生成するクラス"""

    def __init__(self, gpx_file_path: str = None):
        self.gpx_parser = GPXParser(gpx_file_path) if gpx_file_path else None

    def generate_race_id_from_filename(self, filename: str) -> str:
        """ファイル名からrace_idを生成"""
        # 拡張子を除去
        name = os.path.splitext(filename)[0]

        # 日本語の大会名を英語のIDに変換
        race_map = {
            "東京マラソン": "tokyo_marathon_2025",
            "横浜マラソン": "yokohama_marathon_2025",
            "大阪マラソン": "osaka_marathon_2025",
            "京都マラソン": "kyoto_marathon_2025",
            "金沢マラソン": "kanazawa_marathon_2025",
            "千葉アクアラインマラソン": "chiba_marathon_2025",
            "北海道マラソン": "hokkaido_marathon_2025",
        }

        return race_map.get(name, f"{name.lower().replace(' ', '_')}_marathon_2025")

    def generate_race_name(self, filename: str) -> str:
        """ファイル名から大会名を生成"""
        name = os.path.splitext(filename)[0]
        return f"{name}2025"

    def generate_race_date(self, race_id: str) -> str:
        """race_idから適切な開催日を推定"""
        # 実際の大会日程を基にした推定
        date_map = {
            "tokyo_marathon_2025": "2025-03-02",
            "yokohama_marathon_2025": "2025-10-26",
            "osaka_marathon_2025": "2025-02-23",
            "kyoto_marathon_2025": "2025-02-16",
            "kanazawa_marathon_2025": "2025-10-26",
            "chiba_marathon_2025": "2025-10-19",
            "hokkaido_marathon_2025": "2025-08-31",
        }

        return date_map.get(race_id, "2025-10-01")

    def generate_start_time(self, race_id: str) -> str:
        """race_idから適切なスタート時刻を推定"""
        # 一般的なマラソン大会のスタート時刻
        time_map = {
            "tokyo_marathon_2025": "09:10",
            "yokohama_marathon_2025": "08:30",
            "osaka_marathon_2025": "09:00",
            "kyoto_marathon_2025": "09:00",
            "kanazawa_marathon_2025": "08:30",
            "chiba_marathon_2025": "09:00",
            "hokkaido_marathon_2025": "09:00",
        }

        return time_map.get(race_id, "09:00")

    def generate_master_data(
        self,
        race_id: str,
        race_name: str,
        race_date: str,
        start_time: str,
        interval_km: float = 1.0,
    ) -> Dict:
        """マスタデータを生成"""
        if not self.gpx_parser:
            return {}

        # GPXファイルを解析
        track_points = self.gpx_parser.parse_gpx()
        if not track_points:
            print(f"GPXファイルの解析に失敗しました: {self.gpx_parser.gpx_file_path}")
            return {}

        print(
            f"[{race_name}] GPXファイルから {len(track_points)} 個のトラックポイントを読み込みました"
        )

        # 指定間隔のコースポイントを生成
        course_points = self.gpx_parser.generate_kilometer_points(interval_km)
        print(
            f"[{race_name}] {len(course_points)} 個のコースポイントを生成しました（{interval_km}km間隔）"
        )

        # マスタデータの構造を作成
        master_data = {
            "race_name": race_name,
            "race_date": race_date,
            "start_time": start_time,
            "total_distance": 42.195,
            "interval_km": interval_km,  # 間隔情報も記録
            "course_points": course_points,
        }

        return master_data

    def generate_all_master_data(
        self, gpx_folder: str, interval_km: float = 1.0
    ) -> Dict:
        """GPXフォルダ内のすべてのファイルからマスタデータを生成"""
        master_data = {}

        # GPXファイルを検索
        gpx_pattern = os.path.join(gpx_folder, "*.gpx")
        gpx_files = glob.glob(gpx_pattern)

        if not gpx_files:
            print(f"エラー: {gpx_folder} にGPXファイルが見つかりません")
            return {}

        print(f"GPXフォルダ内で {len(gpx_files)} 個のGPXファイルを発見しました")
        print(f"距離間隔: {interval_km}km")
        print("=" * 60)

        for gpx_file in sorted(gpx_files):
            filename = os.path.basename(gpx_file)
            print(f"処理中: {filename}")

            # GPXファイルごとに情報を生成
            race_id = self.generate_race_id_from_filename(filename)
            race_name = self.generate_race_name(filename)
            race_date = self.generate_race_date(race_id)
            start_time = self.generate_start_time(race_id)

            # GPXパーサーを更新
            self.gpx_parser = GPXParser(gpx_file)

            # マスタデータを生成
            race_data = self.generate_master_data(
                race_id, race_name, race_date, start_time, interval_km
            )

            if race_data:
                master_data[race_id] = race_data
                print(f"[{race_name}] マスタデータの生成完了")
            else:
                print(f"[{race_name}] マスタデータの生成に失敗")

            print("-" * 60)

        return master_data

    def save_master_data(
        self,
        race_id: str,
        race_name: str,
        race_date: str,
        start_time: str,
        output_file_path: str,
        interval_km: float = 1.0,
    ) -> bool:
        """マスタデータをJSONファイルに保存（単一ファイル用）"""
        try:
            master_data = self.generate_master_data(
                race_id, race_name, race_date, start_time, interval_km
            )
            if not master_data:
                return False

            final_data = {race_id: master_data}

            with open(output_file_path, "w", encoding="utf-8") as f:
                json.dump(final_data, f, ensure_ascii=False, indent=2)

            print(f"マスタデータを {output_file_path} に保存しました")
            return True

        except Exception as e:
            print(f"マスタデータの保存でエラーが発生しました: {e}")
            return False

    def save_all_master_data(
        self, gpx_folder: str, output_file_path: str, interval_km: float = 1.0
    ) -> bool:
        """すべてのGPXファイルからマスタデータを生成して保存"""
        try:
            master_data = self.generate_all_master_data(gpx_folder, interval_km)
            if not master_data:
                return False

            with open(output_file_path, "w", encoding="utf-8") as f:
                json.dump(master_data, f, ensure_ascii=False, indent=2)

            print("=" * 60)
            print(f"統合マスタデータを {output_file_path} に保存しました")
            print(f"生成された大会数: {len(master_data)}")
            print(f"距離間隔: {interval_km}km")
            for race_id in master_data.keys():
                race_name = master_data[race_id]["race_name"]
                point_count = len(master_data[race_id]["course_points"])
                print(f"  - {race_id}: {race_name} ({point_count}ポイント)")
            return True

        except Exception as e:
            print(f"マスタデータの保存でエラーが発生しました: {e}")
            return False


def main():
    """メイン処理"""
    parser = argparse.ArgumentParser(
        description="GPXファイルからマラソン大会のマスタデータを生成"
    )

    # GPXファイル指定方法を選択
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--gpx-folder",
        help="GPXファイルが格納されているフォルダパス（すべてのGPXファイルを処理）",
    )
    group.add_argument("--gpx-file", help="単一のGPXファイルのパス")

    # 単一ファイル処理時に必要なオプション
    parser.add_argument(
        "--race-id", help="大会ID（例: tokyo_marathon_2025）※単一ファイル処理時に必要"
    )
    parser.add_argument(
        "--race-name", help='大会名（例: "東京マラソン2025"）※単一ファイル処理時に必要'
    )
    parser.add_argument(
        "--race-date", help="開催日（YYYY-MM-DD形式、デフォルト: 推定値）"
    )
    parser.add_argument(
        "--start-time",
        help="スタート時刻（HH:MM形式、デフォルト: 推定値）",
    )
    parser.add_argument(
        "--interval",
        "-i",
        type=float,
        default=1.0,
        help="距離間隔（km）（デフォルト: 1.0km）例: 0.5, 0.25, 2.0",
    )
    parser.add_argument(
        "--output",
        "-o",
        default="race_master.json",
        help="出力ファイル名（デフォルト: race_master.json）",
    )

    args = parser.parse_args()

    print(f"マラソン大会マスタデータ生成ツール")
    print("=" * 60)

    # マスタデータジェネレータを作成
    generator = MasterDataGenerator()

    if args.gpx_folder:
        # フォルダ内のすべてのGPXファイルを処理
        if not os.path.exists(args.gpx_folder):
            print(f"エラー: GPXフォルダが見つかりません: {args.gpx_folder}")
            return 1

        print(f"GPXフォルダ: {args.gpx_folder}")
        print(f"出力ファイル: {args.output}")
        print(f"距離間隔: {args.interval}km")
        print("=" * 60)

        success = generator.save_all_master_data(
            args.gpx_folder, args.output, args.interval
        )

    else:
        # 単一ファイルを処理
        if not args.race_id or not args.race_name:
            print("エラー: 単一ファイル処理時は --race-id と --race-name が必要です")
            return 1

        if not os.path.exists(args.gpx_file):
            print(f"エラー: GPXファイルが見つかりません: {args.gpx_file}")
            return 1

        # デフォルト値の設定
        race_date = args.race_date or datetime.now().strftime("%Y-%m-%d")
        start_time = args.start_time or "09:00"
        output_file = args.output or f"{args.race_id}_master.json"

        print(f"GPXファイル: {args.gpx_file}")
        print(f"大会ID: {args.race_id}")
        print(f"大会名: {args.race_name}")
        print(f"開催日: {race_date}")
        print(f"スタート時刻: {start_time}")
        print(f"距離間隔: {args.interval}km")
        print(f"出力ファイル: {output_file}")
        print("=" * 60)

        generator.gpx_parser = GPXParser(args.gpx_file)

        success = generator.save_master_data(
            args.race_id,
            args.race_name,
            race_date,
            start_time,
            output_file,
            args.interval,
        )

    if success:
        print("マスタデータの生成が完了しました！")
        return 0
    else:
        print("マスタデータの生成に失敗しました。")
        return 1


if __name__ == "__main__":
    exit(main())
