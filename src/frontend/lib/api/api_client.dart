import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:http_parser/http_parser.dart'; // MediaType
import 'package:flutter/foundation.dart' show debugPrint;
import '../models/race.dart';

/* ===================  APIクライアント（詳細ログ + forcedJobId + ポーリング）  =================== */
class ApiClient {
  /// ベースURL
  final String baseUrl;

  /// 詳細ログの有効化
  final bool verbose;

  /// レスポンス本文のダンプを有効化（大きい場合は切り詰め）
  final bool dumpBody;

  /// 本文ダンプの最大文字数
  final int dumpBodyMaxChars;

  /// 任意のロガー。未指定なら debugPrint に出力
  final void Function(String message) logger;

  /// ★固定 jobId。指定時は startGenerate() がHTTPへ飛ばず、このIDを返す
  final String? forcedJobId;

  static void _defaultLogger(String m) => debugPrint(m);
  static int _seq = 0;

  ApiClient({
    this.baseUrl = 'http://127.0.0.1:8000', // 本番環境は別途設定
    this.verbose = true,
    this.dumpBody = false,
    this.dumpBodyMaxChars = 1200,
    this.forcedJobId,
    void Function(String message)? logger,
  }) : logger = logger ?? _defaultLogger;

  /* ---------- 共通ロギング補助 ---------- */
  String _ts() => DateTime.now().toIso8601String();
  String _tag() => '#${++_seq}';
  void _log(String msg) => logger('[${_ts()}] $msg');

  void _logReq(String tag, String method, Uri uri, {Map<String, String>? fields}) {
    if (!verbose) return;
    _log('$tag → $method $uri');
    if (fields != null && fields.isNotEmpty) {
      final pretty = fields.entries.map((e) => '  ${e.key}=${e.value}').join('\n');
      _log('$tag   fields:\n$pretty');
    }
  }

  void _logRes(String tag, http.Response res, Duration elapsed) {
    if (!verbose) return;
    final len = res.body.length;
    final ct = res.headers['content-type'] ?? '-';
    _log('$tag ← ${res.statusCode} (${elapsed.inMilliseconds}ms, ${len}chars, ct=$ct)');
    if (dumpBody) {
      if (len <= dumpBodyMaxChars) {
        _log('$tag   body: ${res.body}');
      } else {
        _log('$tag   body: ${res.body.substring(0, dumpBodyMaxChars)}... (truncated)');
      }
    }
  }

  /// JSONオブジェクトを pretty-print してログ出力（長い場合は切り詰め）
  void _logJsonPreview(String tag, String label, Object? obj) {
    if (!verbose) return;
    try {
      final pretty = const JsonEncoder.withIndent('  ').convert(obj);
      final max = dumpBodyMaxChars;
      final out = pretty.length <= max ? pretty : '${pretty.substring(0, max)}... (truncated)';
      _log('$tag   $label JSON:\n$out');
    } catch (e) {
      _log('$tag   $label (non-serializable): $e');
    }
  }

  T _decode<T>(String tag, String body) {
    try {
      return jsonDecode(body) as T;
    } catch (e) {
      _log('$tag !! JSON decode error: $e');
      rethrow;
    }
  }

  /* ===================  エンドポイント  =================== */

  /// GET /api/races
  /// 既存互換: List<Map> を返す（description, gpx_url も map に含まれる）
  Future<List<Map<String, dynamic>>> fetchRaces() async {
    final tag = _tag();
    final uri = Uri.parse('$baseUrl/api/races');
    _logReq(tag, 'GET', uri);
    final sw = Stopwatch()..start();
    final res = await http.get(uri);
    sw.stop();
    _logRes(tag, res, sw.elapsed);
    if (res.statusCode != 200) {
      throw Exception('大会一覧の取得に失敗: ${res.statusCode}');
    }
    final m = _decode<Map<String, dynamic>>(tag, res.body);
    _logJsonPreview(tag, 'GET /api/races response', m);

    final rawList = (m['races'] as List);
    final list = rawList.map((e) => Map<String, dynamic>.from(e as Map)).toList();

    _log('$tag   races: ${list.length}件');
    if (list.isNotEmpty) {
      final r = list.first;
      final desc = (r['description'] as String?) ?? '';
      final gpx = (r['gpx_url'] as String?) ?? '-';
      final preview = desc.isEmpty ? '-' : (desc.length <= 60 ? desc : '${desc.substring(0, 60)}…');
      _log('$tag   sample race: ${r['race_id']} / ${r['name']} / desc="$preview" / gpx="$gpx"');
    }
    return list;
  }

  /// GET /api/races（型つき取得版）
  /// 新規: RaceInfo モデルで受け取りたい場合はこちらを使用
  Future<List<Race>> fetchRaceInfos() async {
    final tag = _tag();
    final uri = Uri.parse('$baseUrl/api/races');
    _logReq(tag, 'GET', uri);
    final sw = Stopwatch()..start();
    final res = await http.get(uri);
    sw.stop();
    _logRes(tag, res, sw.elapsed);
    if (res.statusCode != 200) {
      throw Exception('大会一覧の取得に失敗: ${res.statusCode}');
    }
    final m = _decode<Map<String, dynamic>>(tag, res.body);
    _logJsonPreview(tag, 'GET /api/races response', m);

    final list = (m['races'] as List)
        .map((e) => Race.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();

    _log('$tag   races: ${list.length}件');
    if (list.isNotEmpty) {
      final r = list.first;
      final desc = r.description ?? '';
      final gpx = r.gpxUrl ?? '-';
      final preview = desc.isEmpty ? '-' : (desc.length <= 60 ? desc : '${desc.substring(0, 60)}…');
      _log('$tag   sample race: ${r.id} / ${r.name} / desc="$preview" / gpx="$gpx"');
    }
    return list;
  }

  /// POST /api/generate-plan (multipart/form-data)
  Future<String> startGenerate({
    required String raceId,
    required String targetPace, // HH:MM:SS
    String? pastExperience,     // 任意
    String? videoPurpose,       // 任意
    List<int>? runningCsvBytes, // 任意（CSV/GPXどちらでもOK。拡張子でct切替）
    String? runningCsvFilename, // 任意（拡張子でct切替）
  }) async {
    final tag = _tag();

    // ★固定IDが設定されている場合はHTTPをスキップして返す
    if (forcedJobId != null && forcedJobId!.isNotEmpty) {
      _logReq(
        tag,
        'POST (SKIPPED: forcedJobId)',
        Uri.parse('$baseUrl/api/generate-plan'),
        fields: {
          'race_id': raceId,
          'target_pace': targetPace,
          if (pastExperience != null && pastExperience.isNotEmpty) 'past_experience': pastExperience,
          if (videoPurpose != null && videoPurpose.isNotEmpty) 'video_purpose': videoPurpose,
          if (runningCsvFilename != null) 'running_data': runningCsvFilename,
        },
      );
      _log('$tag   returning forced job_id=${forcedJobId!}');
      return forcedJobId!;
    }

    final uri = Uri.parse('$baseUrl/api/generate-plan');
    final fields = <String, String>{
      'race_id': raceId,
      'target_pace': targetPace,
      if (pastExperience != null && pastExperience.isNotEmpty)
        'past_experience': pastExperience,
      if (videoPurpose != null && videoPurpose.isNotEmpty)
        'video_purpose': videoPurpose,
    };

    _logReq(tag, 'POST', uri, fields: fields);

    final req = http.MultipartRequest('POST', uri)..fields.addAll(fields);

    // CSV/GPX どちらも許容（拡張子で Content-Type を切替）
    if (runningCsvBytes != null && runningCsvBytes.isNotEmpty) {
      final name = runningCsvFilename ?? 'running.csv';
      final lower = name.toLowerCase();
      MediaType ct;
      if (lower.endsWith('.gpx')) {
        ct = MediaType('application', 'gpx+xml');
      } else if (lower.endsWith('.xml')) {
        ct = MediaType('application', 'xml');
      } else {
        ct = MediaType('text', 'csv');
      }
      req.files.add(http.MultipartFile.fromBytes(
        'running_data',
        runningCsvBytes,
        filename: name,
        contentType: ct,
      ));
      _log('$tag   attach file: $name (ct=${ct.type}/${ct.subtype}, ${runningCsvBytes.length} bytes)');
    }

    final sw = Stopwatch()..start();
    final streamed = await req.send();
    final res = await http.Response.fromStream(streamed);
    sw.stop();
    _logRes(tag, res, sw.elapsed);

    if (res.statusCode != 200) {
      throw Exception('start failed: ${res.statusCode} ${res.body}');
    }
    final m = _decode<Map<String, dynamic>>(tag, res.body);
    _logJsonPreview(tag, 'POST /api/generate-plan response', m);

    final jobId = m['job_id'] as String;
    _log('$tag   job_id=$jobId');
    return jobId;
  }

  /// GET /api/jobs/{job_id}/important-points/status
  Future<bool> areKeypointsCompleted(String jobId) async {
    final tag = _tag();
    final uri = Uri.parse('$baseUrl/api/jobs/$jobId/important-points/status');
    _logReq(tag, 'GET', uri);
    final sw = Stopwatch()..start();
    final res = await http.get(uri);
    sw.stop();
    _logRes(tag, res, sw.elapsed);

    if (res.statusCode != 200) {
      throw Exception('keypoints status failed: ${res.statusCode}');
    }
    final m = _decode<Map<String, dynamic>>(tag, res.body);
    _logJsonPreview(tag, 'GET important-points/status response', m);

    final status = m['status'] as String? ?? 'unknown';
    final completed = status == 'completed';
    _log('$tag   keypoints.status=$status  -> completed=$completed');
    return completed;
  }

  /// GET /api/jobs/{job_id}/important-points
  Future<List<ImportantPoint>> fetchImportantPoints(String jobId) async {
    final tag = _tag();
    final uri = Uri.parse('$baseUrl/api/jobs/$jobId/important-points');
    _logReq(tag, 'GET', uri);
    final sw = Stopwatch()..start();
    final res = await http.get(uri);
    sw.stop();
    _logRes(tag, res, sw.elapsed);

    if (res.statusCode != 200) {
      throw Exception('important points failed: ${res.statusCode}');
    }
    final m = _decode<Map<String, dynamic>>(tag, res.body);
    _logJsonPreview(tag, 'GET important-points response', m);

    final data = (m['data'] as List).cast<Map<String, dynamic>>();
    final pts = data.map(ImportantPoint.fromJson).toList()
      ..sort((a, b) => a.kilometer.compareTo(b.kilometer));

    _log(
      '$tag   points: ${pts.length}件 '
      '(km: ${pts.isNotEmpty ? pts.first.kilometer : '-'}..${pts.isNotEmpty ? pts.last.kilometer : '-'})'
    );
    if (pts.isNotEmpty) {
      final p0 = pts.first;
      _log(
        '$tag   sample point: ${p0.pointId} / ${p0.location} '
        '(km=${p0.kilometer}, eta=${p0.estimatedPassageTime ?? '-'}, '
        'temp=${p0.temperature}, cond=${p0.weatherCondition ?? '-'})'
      );
    }
    return pts;
  }

  /// GET /api/jobs/{job_id}/video-status
  Future<bool> isVideoCompleted(String jobId) async {
    final tag = _tag();
    final uri = Uri.parse('$baseUrl/api/jobs/$jobId/video-status');
    _logReq(tag, 'GET', uri);
    final sw = Stopwatch()..start();
    final res = await http.get(uri);
    sw.stop();
    _logRes(tag, res, sw.elapsed);

    if (res.statusCode != 200) {
      throw Exception('video status failed: ${res.statusCode}');
    }
    final m = _decode<Map<String, dynamic>>(tag, res.body);
    _logJsonPreview(tag, 'GET video-status response', m);

    final status = m['status'] as String? ?? 'unknown';
    final completed = status == 'completed';
    _log('$tag   video.status=$status  -> completed=$completed');
    return completed;
  }

  /// GET /api/jobs/{job_id}/video -> [{point_id, video_url}]
  Future<List<VideoInfo>> fetchVideos(String jobId) async {
    final tag = _tag();
    final uri = Uri.parse('$baseUrl/api/jobs/$jobId/video');
    _logReq(tag, 'GET', uri);
    final sw = Stopwatch()..start();
    final res = await http.get(uri);
    sw.stop();
    _logRes(tag, res, sw.elapsed);

    if (res.statusCode != 200) {
      throw Exception('get video failed: ${res.statusCode}');
    }
    final m = _decode<Map<String, dynamic>>(tag, res.body);
    _logJsonPreview(tag, 'GET video response', m);

    final data = (m['data'] as List).cast<Map<String, dynamic>>();
    final list = data
        .map((e) => VideoInfo(
              pointId: (e['point_id'] as String?) ?? '',
              url: (e['video_url'] as String?) ?? '',
            ))
        .where((v) => v.pointId.isNotEmpty && v.url.isNotEmpty)
        .toList();
    _log('$tag   videos: ${list.length}件');
    if (list.isNotEmpty) {
      _log('$tag   sample video: ${list.first.pointId} -> ${list.first.url}');
    }
    return list;
  }

  /* ===================  ポーリング・ヘルパ（最大15分）  =================== */

  Future<bool> waitForKeypointsCompleted(
    String jobId, {
    Duration timeout = const Duration(minutes: 15),
    Duration interval = const Duration(seconds: 5),
  }) async {
    final tag = _tag();
    final start = DateTime.now();
    var attempts = 0;
    while (DateTime.now().difference(start) < timeout) {
      attempts++;
      final done = await areKeypointsCompleted(jobId);
      final elapsed = DateTime.now().difference(start).inSeconds;
      _log('$tag   poll[keypoints] attempt=$attempts elapsed=${elapsed}s done=$done');
      if (done) return true;
      await Future.delayed(interval);
    }
    _log('$tag !! keypoints polling timed out after ${timeout.inMinutes}min');
    return false;
  }

  Future<bool> waitForVideoCompleted(
    String jobId, {
    Duration timeout = const Duration(minutes: 15),
    Duration interval = const Duration(seconds: 5),
  }) async {
    final tag = _tag();
    final start = DateTime.now();
    var attempts = 0;
    while (DateTime.now().difference(start) < timeout) {
      attempts++;
      final done = await isVideoCompleted(jobId);
      final elapsed = DateTime.now().difference(start).inSeconds;
      _log('$tag   poll[video] attempt=$attempts elapsed=${elapsed}s done=$done');
      if (done) return true;
      await Future.delayed(interval);
    }
    _log('$tag !! video polling timed out after ${timeout.inMinutes}min');
    return false;
  }
}

/* ===================  モデル  =================== */
class ImportantPoint {
  final String pointId;
  final double kilometer;
  final String location;

  /// 目標ペースでの通過予定時刻（"HH:MM:SS"）
  final String? estimatedPassageTime;

  final double? temperature;
  final double? apparentTemperature;
  final double? humidity;
  final double? windStrength;
  final String? windDirection;
  final String? weatherCondition;
  final String? surroundings;
  final String? advice;

  ImportantPoint({
    required this.pointId,
    required this.kilometer,
    required this.location,
    this.estimatedPassageTime,  // ★追加
    this.temperature,
    this.apparentTemperature,
    this.humidity,
    this.windStrength,
    this.windDirection,
    this.weatherCondition,
    this.surroundings,
    this.advice,
  });

  factory ImportantPoint.fromJson(Map<String, dynamic> j) => ImportantPoint(
        pointId: (j['point_id'] as String?) ?? '',
        kilometer: (j['kilometer'] as num?)?.toDouble() ?? 0.0,
        location: (j['location'] as String?) ?? '',
        estimatedPassageTime: j['estimated_passage_time'] as String?, // ★追加
        temperature: (j['temperature'] as num?)?.toDouble(),
        apparentTemperature: (j['apparent_temperature'] as num?)?.toDouble(),
        humidity: (j['humidity'] as num?)?.toDouble(),
        windStrength: (j['wind_strength'] as num?)?.toDouble(),
        windDirection: j['wind_direction'] as String?,
        weatherCondition: j['weather_condition'] as String?,
        surroundings: j['surroundings'] as String?,
        advice: j['advice'] as String?,
      );
}

class VideoInfo {
  final String pointId;
  final String url;
  VideoInfo({required this.pointId, required this.url});
}

class PointWithVideo {
  final ImportantPoint point;
  final String? videoUrl;
  PointWithVideo({required this.point, required this.videoUrl});
  String get pointId => point.pointId;
}
