#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
マラソンコース可視化ツール

race_master.jsonから指定された大会のコース情報を読み込み、
Foliumを使用してインタラクティブな地図上にコースを描画する。

Usage:
    python visualize_course.py [options]

Example:
    python visualize_course.py --race-id tokyo_marathon_2025
    python visualize_course.py --list
"""

import json
import folium
from folium import plugins
import webbrowser
import os
import argparse
from typing import Dict, List, Tuple
import math


class MarathonCourseVisualizer:
    """マラソンコースを地図上に可視化するクラス"""

    def __init__(self, race_master_file: str = "race_master.json"):
        self.race_master_file = race_master_file
        self.race_data = self.load_race_data()

    def load_race_data(self) -> Dict:
        """race_master.jsonからデータを読み込み"""
        try:
            with open(self.race_master_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"ファイル読み込みエラー: {e}")
            return {}

    def get_course_coordinates(self, race_id: str) -> List[Tuple[float, float]]:
        """指定された大会のコース座標を取得"""
        if race_id not in self.race_data:
            print(f"大会ID '{race_id}' が見つかりません")
            return []

        course_points = self.race_data[race_id].get("course_points", [])
        coordinates = []

        for point in course_points:
            lat = point.get("latitude")
            lon = point.get("longitude")
            if lat is not None and lon is not None:
                coordinates.append((lat, lon))

        return coordinates

    def calculate_map_center(
        self, coordinates: List[Tuple[float, float]]
    ) -> Tuple[float, float]:
        """座標リストの中心点を計算"""
        if not coordinates:
            return (0, 0)

        avg_lat = sum(coord[0] for coord in coordinates) / len(coordinates)
        avg_lon = sum(coord[1] for coord in coordinates) / len(coordinates)

        return (avg_lat, avg_lon)

    def calculate_map_bounds(
        self, coordinates: List[Tuple[float, float]]
    ) -> Tuple[float, float, float, float]:
        """座標リストの境界を計算"""
        if not coordinates:
            return (0, 0, 0, 0)

        lats = [coord[0] for coord in coordinates]
        lons = [coord[1] for coord in coordinates]

        return (min(lats), max(lats), min(lons), max(lons))

    def create_course_map(
        self, race_id: str, output_file: str = None, auto_open: bool = True
    ) -> str:
        """マラソンコースの地図を作成"""
        if race_id not in self.race_data:
            print(f"大会ID '{race_id}' が見つかりません")
            return ""

        race_info = self.race_data[race_id]
        race_name = race_info.get("race_name", race_id)
        course_points = race_info.get("course_points", [])

        if not course_points:
            print(f"コースポイントが見つかりません: {race_id}")
            return ""

        # 座標を取得
        coordinates = self.get_course_coordinates(race_id)
        if not coordinates:
            print("有効な座標が見つかりません")
            return ""

        # 地図の中心と境界を計算
        center_lat, center_lon = self.calculate_map_center(coordinates)
        min_lat, max_lat, min_lon, max_lon = self.calculate_map_bounds(coordinates)

        print(f"地図作成中: {race_name}")
        print(f"座標数: {len(coordinates)}")
        print(f"中心座標: ({center_lat:.6f}, {center_lon:.6f})")
        print(
            f"境界: 緯度 {min_lat:.6f}～{max_lat:.6f}, 経度 {min_lon:.6f}～{max_lon:.6f}"
        )

        # Folium地図を作成
        m = folium.Map(
            location=[center_lat, center_lon], zoom_start=12, tiles="OpenStreetMap"
        )

        # コースラインを描画
        folium.PolyLine(
            locations=coordinates,
            color="red",
            weight=4,
            opacity=0.8,
            popup=f"{race_name} コース",
        ).add_to(m)

        # 重要ポイントにマーカーを追加
        self.add_course_markers(m, course_points, race_name)

        # 距離情報を追加
        self.add_distance_info(m, course_points)

        # 地図の境界を設定
        m.fit_bounds([[min_lat, min_lon], [max_lat, max_lon]])

        # 出力ファイル名を決定
        if output_file is None:
            output_file = f"{race_id}_course_map.html"

        # HTMLファイルに保存
        m.save(output_file)
        print(f"地図を {output_file} に保存しました")

        # ブラウザで自動的に開く
        if auto_open:
            try:
                file_path = os.path.abspath(output_file)
                webbrowser.open(f"file://{file_path}")
                print("ブラウザで地図を開きました")
            except Exception as e:
                print(f"ブラウザでの自動表示に失敗: {e}")

        return output_file

    def add_course_markers(
        self, map_obj: folium.Map, course_points: List[Dict], race_name: str
    ):
        """コース上の重要ポイントにマーカーを追加"""
        important_distances = [0, 5, 10, 15, 20, 25, 30, 35, 40, 42.195]

        for point in course_points:
            distance = point.get("distance_km", 0)

            # 重要な距離地点のみマーカーを表示
            if distance in important_distances or distance % 10 == 0:
                lat = point.get("latitude")
                lon = point.get("longitude")
                description = point.get("description", "")
                elevation = point.get("elevation", 0)
                aid_items = point.get("aid", [])

                if lat is not None and lon is not None:
                    # マーカーの色を距離に応じて変更
                    if distance == 0:
                        color = "green"
                        icon = "play"
                    elif distance == 42.195:
                        color = "red"
                        icon = "stop"
                    elif distance in [10, 20, 30, 40]:
                        color = "blue"
                        icon = "info-sign"
                    elif aid_items:
                        color = "orange"
                        icon = "tint"
                    else:
                        color = "gray"
                        icon = "map-marker"

                    # ポップアップ内容を作成
                    popup_text = f"""
                    <b>{distance}km地点</b><br>
                    <b>大会:</b> {race_name}<br>
                    <b>説明:</b> {description}<br>
                    <b>標高:</b> {elevation}m<br>
                    <b>座標:</b> ({lat:.6f}, {lon:.6f})
                    """

                    if aid_items:
                        popup_text += f"<br><b>エイド:</b> {', '.join(aid_items)}"

                    folium.Marker(
                        location=[lat, lon],
                        popup=folium.Popup(popup_text, max_width=300),
                        tooltip=f"{distance}km",
                        icon=folium.Icon(color=color, icon=icon),
                    ).add_to(map_obj)

    def add_distance_info(self, map_obj: folium.Map, course_points: List[Dict]):
        """距離情報を地図に追加"""
        total_distance = max(point.get("distance_km", 0) for point in course_points)
        total_points = len(course_points)

        # 凡例を作成
        legend_html = f"""
        <div style="position: fixed; 
                    top: 10px; right: 10px; width: 200px; height: auto; 
                    background-color: white; border:2px solid grey; z-index:9999; 
                    font-size:14px; padding: 10px">
        <h4>コース情報</h4>
        <p><b>総距離:</b> {total_distance}km</p>
        <p><b>ポイント数:</b> {total_points}個</p>
        <hr>
        <p><i class="fa fa-play" style="color:green"></i> スタート地点</p>
        <p><i class="fa fa-stop" style="color:red"></i> ゴール地点</p>
        <p><i class="fa fa-info-sign" style="color:blue"></i> 10km間隔地点</p>
        <p><i class="fa fa-tint" style="color:orange"></i> エイドステーション</p>
        </div>
        """

        map_obj.get_root().html.add_child(folium.Element(legend_html))

    def validate_coordinates(self, race_id: str) -> Dict:
        """座標の妥当性を検証"""
        if race_id not in self.race_data:
            return {"error": f"大会ID '{race_id}' が見つかりません"}

        course_points = self.race_data[race_id].get("course_points", [])
        coordinates = self.get_course_coordinates(race_id)

        if not coordinates:
            return {"error": "有効な座標が見つかりません"}

        # 座標の範囲をチェック
        lats = [coord[0] for coord in coordinates]
        lons = [coord[1] for coord in coordinates]

        # 座標間の距離を計算
        total_calculated_distance = 0
        for i in range(1, len(coordinates)):
            prev_coord = coordinates[i - 1]
            curr_coord = coordinates[i]
            distance = self.calculate_distance(
                prev_coord[0], prev_coord[1], curr_coord[0], curr_coord[1]
            )
            total_calculated_distance += distance

        return {
            "race_id": race_id,
            "race_name": self.race_data[race_id].get("race_name", ""),
            "total_points": len(coordinates),
            "coordinate_range": {
                "lat_min": min(lats),
                "lat_max": max(lats),
                "lon_min": min(lons),
                "lon_max": max(lons),
            },
            "calculated_total_distance_km": round(total_calculated_distance, 3),
            "registered_total_distance_km": self.race_data[race_id].get(
                "total_distance", 0
            ),
            "distance_difference_km": round(
                abs(
                    total_calculated_distance
                    - self.race_data[race_id].get("total_distance", 0)
                ),
                3,
            ),
        }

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

    def list_available_races(self) -> Dict:
        """利用可能な大会一覧を取得"""
        races = {}
        for race_id, race_info in self.race_data.items():
            races[race_id] = {
                "race_name": race_info.get("race_name", race_id),
                "race_date": race_info.get("race_date", "日付不明"),
                "points_count": len(race_info.get("course_points", [])),
            }
        return races


def main():
    """メイン処理"""
    parser = argparse.ArgumentParser(description="マラソンコース可視化ツール")
    parser.add_argument("--race-id", "-r", help="可視化する大会ID")
    parser.add_argument(
        "--master-file",
        "-m",
        default="race_master.json",
        help="マスタデータファイル（デフォルト: race_master.json）",
    )
    parser.add_argument("--output", "-o", help="出力HTMLファイル名")
    parser.add_argument(
        "--no-open", action="store_true", help="ブラウザで自動的に開かない"
    )
    parser.add_argument(
        "--list", "-l", action="store_true", help="利用可能な大会一覧を表示"
    )
    parser.add_argument("--validate", "-v", action="store_true", help="座標を検証")

    args = parser.parse_args()

    print("マラソンコース可視化ツール")
    print("=" * 40)

    # 可視化ツールを初期化
    visualizer = MarathonCourseVisualizer(args.master_file)

    if not visualizer.race_data:
        print(
            f"マスタデータファイルが見つからないか、読み込めません: {args.master_file}"
        )
        return 1

    # 大会一覧表示
    if args.list:
        races = visualizer.list_available_races()
        print("=== 利用可能な大会一覧 ===")
        for race_id, race_info in races.items():
            print(
                f"- {race_id}: {race_info['race_name']} ({race_info['race_date']}) - {race_info['points_count']}ポイント"
            )
        return 0

    # 大会IDが指定されていない場合は一覧表示
    if not args.race_id:
        races = visualizer.list_available_races()
        print("大会IDが指定されていません。利用可能な大会:")
        for race_id, race_info in races.items():
            print(f"  {race_id}: {race_info['race_name']}")
        print("\n使用例: python visualize_course.py --race-id tokyo_marathon_2025")
        return 1

    # 座標検証
    if args.validate:
        print(f"座標検証中: {args.race_id}")
        validation_result = visualizer.validate_coordinates(args.race_id)

        if "error" in validation_result:
            print(f"エラー: {validation_result['error']}")
            return 1

        # 検証結果を表示
        print("=== 座標検証結果 ===")
        for key, value in validation_result.items():
            if isinstance(value, dict):
                print(f"{key}:")
                for sub_key, sub_value in value.items():
                    print(f"  {sub_key}: {sub_value}")
            else:
                print(f"{key}: {value}")
        print()

    # 地図を作成
    print("地図作成中...")
    output_file = visualizer.create_course_map(
        args.race_id, args.output, auto_open=not args.no_open
    )

    if output_file and os.path.exists(output_file):
        print(f"\n地図が正常に作成されました: {output_file}")
        return 0
    else:
        print("地図の作成に失敗しました")
        return 1


if __name__ == "__main__":
    exit(main())
