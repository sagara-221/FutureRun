#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
天気予報データ取得機能
機能設計書10に基づく実装

- 5日以内: OpenWeatherMap APIで気象予報を取得
- それ以降: Open-Meteo APIで1年前の気象データを取得
- 時刻補間機能付き
"""

import os
import requests
import math
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional
import pytz


def get_weather_forecast_data(
    lat: float, lon: float, target_datetime: datetime
) -> Optional[Dict[str, Any]]:
    """
    指定した日時の天気予報データを取得する

    Args:
        lat (float): 緯度
        lon (float): 経度
        target_datetime (datetime): 取得したい日時（JST）

    Returns:
        Dict[str, Any]: 天気予報データ
        None: エラーが発生した場合
    """
    # JSTをUTCに変換
    if target_datetime.tzinfo is None:
        jst = pytz.timezone("Asia/Tokyo")
        target_datetime = jst.localize(target_datetime)

    target_utc = target_datetime.astimezone(timezone.utc)
    now_utc = datetime.now(timezone.utc)

    # 現在時刻からの差を計算
    time_diff = target_utc - now_utc
    hours_diff = time_diff.total_seconds() / 3600

    if 0 <= hours_diff <= 120:  # 5日以内
        return _get_openweather_forecast(lat, lon, target_utc)
    else:
        # 1年前の同じ日時のデータを取得
        one_year_ago = target_datetime.replace(year=target_datetime.year - 1)
        return _get_historical_weather(lat, lon, one_year_ago)


def _get_openweather_forecast(
    lat: float, lon: float, target_datetime: datetime
) -> Optional[Dict[str, Any]]:
    """OpenWeatherMap APIから気象予報を取得"""
    api_key = os.getenv("OPENWEATHER_API_KEY")
    if not api_key:
        print("Error: OPENWEATHER_API_KEY environment variable is not set")
        return None

    url = "http://api.openweathermap.org/data/2.5/forecast"
    params = {"lat": lat, "lon": lon, "appid": api_key, "units": "metric", "lang": "ja"}

    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()

        # 指定時刻に最も近い2つのデータポイントを取得して補間
        return _interpolate_openweather_data(data, target_datetime)

    except requests.exceptions.RequestException as e:
        print(f"OpenWeatherMap API error: {e}")
        return None


def _get_historical_weather(
    lat: float, lon: float, target_datetime: datetime
) -> Optional[Dict[str, Any]]:
    """Open-Meteo APIから1年前の気象データを取得"""
    target_date = target_datetime.strftime("%Y-%m-%d")
    target_hour = target_datetime.hour
    target_minute = target_datetime.minute

    url = "https://archive-api.open-meteo.com/v1/archive"
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": target_date,
        "end_date": target_date,
        "hourly": "temperature_2m,relativehumidity_2m,windspeed_10m,winddirection_10m,weathercode,precipitation",
        "timezone": "Asia/Tokyo",
    }

    try:
        response = requests.get(url, params=params)
        response.raise_for_status()
        data = response.json()

        hourly_data = data.get("hourly", {})
        if not hourly_data:
            print("Historical weather data not found")
            return None

        # 時刻補間を実行
        return _interpolate_historical_data(
            hourly_data, target_hour, target_minute, target_datetime
        )

    except requests.exceptions.RequestException as e:
        print(f"Open-Meteo API error: {e}")
        return None


def _interpolate_openweather_data(
    data: Dict[str, Any], target_datetime: datetime
) -> Optional[Dict[str, Any]]:
    """OpenWeatherMapのデータを時刻補間"""
    forecasts = data["list"]
    target_timestamp = target_datetime.timestamp()

    # 指定時刻に最も近い前後のデータを検索
    before_forecast = None
    after_forecast = None

    for forecast in forecasts:
        forecast_timestamp = forecast["dt"]

        if forecast_timestamp <= target_timestamp:
            before_forecast = forecast
        elif forecast_timestamp > target_timestamp and after_forecast is None:
            after_forecast = forecast
            break

    if before_forecast is None and after_forecast is None:
        return None

    # 補間計算
    if before_forecast is None:
        # 最初のデータより前の時刻
        result_data = after_forecast
        weight = 0.0
    elif after_forecast is None:
        # 最後のデータより後の時刻
        result_data = before_forecast
        weight = 1.0
    else:
        # 補間計算
        before_time = before_forecast["dt"]
        after_time = after_forecast["dt"]
        time_range = after_time - before_time

        if time_range > 0:
            weight = (target_timestamp - before_time) / time_range
        else:
            weight = 0.0

        # データ補間
        result_data = _interpolate_forecast_values(
            before_forecast, after_forecast, weight
        )

    # 統一フォーマットに変換
    return _format_openweather_output(result_data, data["city"], target_datetime)


def _interpolate_historical_data(
    hourly_data: Dict[str, Any],
    target_hour: int,
    target_minute: int,
    target_datetime: datetime,
) -> Optional[Dict[str, Any]]:
    """Open-Meteoの時間別データを補間"""
    if target_hour >= len(hourly_data["time"]):
        return None

    # 補間計算（例：9:10 = 9:00の5/6 + 10:00の1/6）
    weight = target_minute / 60.0

    if target_hour == 23 or target_hour + 1 >= len(hourly_data["time"]):
        # 最後の時刻または範囲外の場合、補間なし
        hour_index = target_hour
        interpolated_data = {
            "temperature": hourly_data["temperature_2m"][hour_index],
            "humidity": hourly_data["relativehumidity_2m"][hour_index],
            "wind_speed": _kmh_to_ms(hourly_data["windspeed_10m"][hour_index]),
            "wind_direction": hourly_data["winddirection_10m"][hour_index],
            "weather_code": hourly_data["weathercode"][hour_index],
            "precipitation": hourly_data["precipitation"][hour_index],
        }
    else:
        # 補間計算
        hour1_idx = target_hour
        hour2_idx = target_hour + 1

        interpolated_data = {
            "temperature": _interpolate_value(
                hourly_data["temperature_2m"][hour1_idx],
                hourly_data["temperature_2m"][hour2_idx],
                weight,
            ),
            "humidity": _interpolate_value(
                hourly_data["relativehumidity_2m"][hour1_idx],
                hourly_data["relativehumidity_2m"][hour2_idx],
                weight,
            ),
            "wind_speed": _interpolate_value(
                _kmh_to_ms(hourly_data["windspeed_10m"][hour1_idx]),
                _kmh_to_ms(hourly_data["windspeed_10m"][hour2_idx]),
                weight,
            ),
            "wind_direction": hourly_data["winddirection_10m"][
                hour1_idx
            ],  # 風向きは補間しない
            "weather_code": hourly_data["weathercode"][
                hour1_idx
            ],  # 天気コードは補間しない
            "precipitation": _interpolate_value(
                hourly_data["precipitation"][hour1_idx],
                hourly_data["precipitation"][hour2_idx],
                weight,
            ),
        }

    # 統一フォーマットに変換
    return _format_historical_output(interpolated_data, target_datetime)


def _interpolate_forecast_values(
    before: Dict[str, Any], after: Dict[str, Any], weight: float
) -> Dict[str, Any]:
    """2つのOpenWeatherMap予報データを補間"""
    result = before.copy()

    # 数値データの補間
    result["main"]["temp"] = _interpolate_value(
        before["main"]["temp"], after["main"]["temp"], weight
    )
    result["main"]["feels_like"] = _interpolate_value(
        before["main"]["feels_like"], after["main"]["feels_like"], weight
    )
    result["main"]["humidity"] = _interpolate_value(
        before["main"]["humidity"], after["main"]["humidity"], weight
    )

    # 風速の補間
    if "wind" in before and "wind" in after:
        result["wind"]["speed"] = _interpolate_value(
            before.get("wind", {}).get("speed", 0),
            after.get("wind", {}).get("speed", 0),
            weight,
        )

    # 降水量の補間
    before_rain = before.get("rain", {}).get("3h", 0)
    after_rain = after.get("rain", {}).get("3h", 0)
    if "rain" not in result:
        result["rain"] = {}
    result["rain"]["3h"] = _interpolate_value(before_rain, after_rain, weight)

    return result


def _interpolate_value(
    val1: Optional[float], val2: Optional[float], weight: float
) -> float:
    """2つの値を重み付け補間"""
    if val1 is None or val2 is None:
        return val1 if val1 is not None else val2
    return val1 * (1 - weight) + val2 * weight


def _kmh_to_ms(speed_kmh: float) -> float:
    """km/hをm/sに変換"""
    return speed_kmh / 3.6


def _calculate_feels_like_temperature(
    temperature: float, humidity: float, wind_speed: float
) -> float:
    """
    Steadman (1994) の体感気温を計算

    Args:
        temperature (float): 気温 (°C)
        humidity (float): 湿度 (%)
        wind_speed (float): 風速 (m/s)

    Returns:
        float: 体感気温 (°C)
    """
    # 水蒸気圧 (hPa)
    e = (
        (humidity / 100.0)
        * 6.105
        * math.exp((17.27 * temperature) / (237.7 + temperature))
    )

    # Steadman (1994) の体感気温計算式
    apparent_temp = temperature + 0.33 * e - 0.70 * wind_speed - 4.00

    return round(apparent_temp, 1)


def _get_wind_direction_name(degrees: float) -> str:
    """風向きの角度を日本語方角に変換"""
    if degrees is None:
        return "無風"

    directions = [
        "北",
        "北北東",
        "北東",
        "東北東",
        "東",
        "東南東",
        "南東",
        "南南東",
        "南",
        "南南西",
        "南西",
        "西南西",
        "西",
        "西北西",
        "北西",
        "北北西",
    ]
    index = int((degrees + 11.25) / 22.5) % 16
    return directions[index]


def _get_weather_description(code: int) -> str:
    """Open-Meteoの天気コードを日本語に変換"""
    weather_codes = {
        0: "晴天",
        1: "概ね晴れ",
        2: "部分的に曇り",
        3: "曇り",
        45: "霧",
        48: "着氷霧",
        51: "軽い霧雨",
        53: "霧雨",
        55: "濃い霧雨",
        61: "軽い雨",
        63: "雨",
        65: "激しい雨",
        71: "軽い雪",
        73: "雪",
        75: "激しい雪",
        80: "軽いにわか雨",
        81: "にわか雨",
        82: "激しいにわか雨",
        95: "雷雨",
        96: "軽い雹を伴う雷雨",
        99: "激しい雹を伴う雷雨",
    }
    return weather_codes.get(code, f"天気コード: {code}")


def _format_openweather_output(
    forecast_data: Dict[str, Any], city_info: Dict[str, Any], target_datetime: datetime
) -> Dict[str, Any]:
    """OpenWeatherMapのデータを統一フォーマットに変換"""
    jst = pytz.timezone("Asia/Tokyo")
    target_jst = target_datetime.astimezone(jst)

    weather = forecast_data["weather"][0]
    main = forecast_data["main"]
    wind = forecast_data.get("wind", {})

    # 体感気温を計算
    temperature = main["temp"]
    humidity = main["humidity"]
    wind_speed = wind.get("speed", 0)
    calculated_feels_like = _calculate_feels_like_temperature(
        temperature, humidity, wind_speed
    )

    return {
        "時刻": target_jst.strftime("%Y-%m-%d %H:%M JST"),
        "天気概況": weather["description"],
        "気温": {
            "現在": round(main["temp"], 1),
            "最高": round(main.get("temp_max", main["temp"]), 1),
            "最低": round(main.get("temp_min", main["temp"]), 1),
        },
        "体感気温": calculated_feels_like,
        "湿度": main["humidity"],
        "風向": _get_wind_direction_name(wind.get("deg", 0)),
        "風速": round(wind.get("speed", 0), 1),
        "降水確率": (
            forecast_data.get("pop", 0) * 100 if "pop" in forecast_data else None
        ),
        "降水量": round(forecast_data.get("rain", {}).get("3h", 0), 1),
    }


def _format_historical_output(
    weather_data: Dict[str, Any], target_datetime: datetime
) -> Dict[str, Any]:
    """Open-Meteoのデータを統一フォーマットに変換"""
    jst = pytz.timezone("Asia/Tokyo")
    target_jst = target_datetime.astimezone(jst)

    # 体感気温を計算
    temperature = weather_data["temperature"]
    humidity = weather_data["humidity"]
    wind_speed = weather_data["wind_speed"]
    calculated_feels_like = _calculate_feels_like_temperature(
        temperature, humidity, wind_speed
    )

    return {
        "時刻": target_jst.strftime("%Y-%m-%d %H:%M JST"),
        "天気概況": _get_weather_description(weather_data["weather_code"]),
        "気温": {
            "現在": round(weather_data["temperature"], 1),
            "最高": round(
                weather_data["temperature"], 1
            ),  # 時刻データなので現在気温と同じ
            "最低": round(weather_data["temperature"], 1),
        },
        "体感気温": calculated_feels_like,
        "湿度": round(weather_data["humidity"]),
        "風向": _get_wind_direction_name(weather_data["wind_direction"]),
        "風速": round(weather_data["wind_speed"], 1),
        "降水量": round(weather_data["precipitation"], 1),
    }


# 使用例とテスト
if __name__ == "__main__":
    print("🌤️ 天気予報データ取得機能テスト")
    print("=" * 50)

    # Steadman (1994) の体感気温計算テスト
    print("\n🌡️ Steadman (1994) 体感気温計算テスト")
    test_temp = 30
    test_humidity = 70
    test_wind = 2  # m/s
    test_result = _calculate_feels_like_temperature(test_temp, test_humidity, test_wind)
    print(f"気温: {test_temp}°C, 湿度: {test_humidity}%, 風速: {test_wind}m/s")
    print(f"体感気温: {test_result}°C")

    # 上大岡の座標
    lat = 35.4065189
    lon = 139.5981688

    # テスト1: 5日以内の予報（OpenWeatherMap）
    print("\n📍 テスト1: 3日後の天気予報")
    future_time = datetime.now() + timedelta(days=3, hours=2, minutes=30)
    weather_data = get_weather_forecast_data(lat, lon, future_time)

    if weather_data:
        print(f"時刻: {weather_data['時刻']}")
        print(f"天気: {weather_data['天気概況']}")
        print(f"気温: {weather_data['気温']['現在']}°C")
        print(f"体感気温: {weather_data['体感気温']}°C")
        print(f"湿度: {weather_data['湿度']}%")
        print(f"風: {weather_data['風向']}の風 {weather_data['風速']} m/s")
    else:
        print("❌ 予報データの取得に失敗しました")

    # テスト2: 6日以上先（1年前のデータ）
    print("\n📍 テスト2: 10日後の天気予報（1年前データ）")
    far_future_time = datetime.now() + timedelta(days=10, hours=1, minutes=45)
    historical_data = get_weather_forecast_data(lat, lon, far_future_time)

    if historical_data:
        print(f"時刻: {historical_data['時刻']}")
        print(f"天気: {historical_data['天気概況']}")
        print(f"気温: {historical_data['気温']['現在']}°C")
        print(f"体感気温: {historical_data['体感気温']}°C")
        print(f"湿度: {historical_data['湿度']}%")
        print(f"風: {historical_data['風向']}の風 {historical_data['風速']} m/s")
        print(f"降水量: {historical_data['降水量']} mm")
    else:
        print("❌ 過去データの取得に失敗しました")

    print("\n✨ テスト完了")
