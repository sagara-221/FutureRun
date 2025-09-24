// lib/models/race.dart
/// 大会情報モデル
/// API 例:
/// {
///   "race_id": "tokyo_marathon_2025",
///   "name": "東京マラソン2025",
///   "date": "2025-03-02",
///   "description": "東京の名所を巡るフラットなコース",
///   "gpx_url": "https://storage.googleapis.com/.../tokyo_marathon_2025.gpx"
/// }
class Race {
  /// API: race_id
  final String id;

  /// API: name
  final String name;

  /// API: date (任意)
  final String? date;

  /// API: description (任意)
  final String? description;

  /// API: gpx_url (任意) — コースGPXのダウンロードURL
  final String? gpxUrl;

  const Race({
    required this.id,
    required this.name,
    this.date,
    this.description,
    this.gpxUrl,
  });

  factory Race.fromJson(Map<String, dynamic> j) => Race(
        id: (j['race_id'] ?? j['id'] ?? '') as String,
        name: (j['name'] ?? '') as String,
        date: j['date'] as String?,
        description: j['description'] as String?,
        gpxUrl: j['gpx_url'] as String?, // ★追加
      );

  Map<String, dynamic> toJson() => {
        'race_id': id,
        'name': name,
        if (date != null) 'date': date,
        if (description != null) 'description': description,
        if (gpxUrl != null) 'gpx_url': gpxUrl, // ★追加
      };
}
