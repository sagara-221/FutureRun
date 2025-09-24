import 'dart:async';
import 'package:flutter/material.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart';
import 'package:http/http.dart' as http;
import 'package:xml/xml.dart' as xml;

/// Web向け：外部の GPX を読み込んで GoogleMap に表示するウィジェット
class GpxGoogleMap extends StatefulWidget {
  final String gpxUrl;             // 例: "https://.../course.gpx"
  final double height;             // マップの高さ
  final bool showStartEndMarkers;  // Start/Finish マーカー表示
  final int strokeWidth;           // ポリライン太さ

  const GpxGoogleMap({
    super.key,
    required this.gpxUrl,
    this.height = 420,
    this.showStartEndMarkers = true,
    this.strokeWidth = 4,
  });

  @override
  State<GpxGoogleMap> createState() => _GpxGoogleMapState();
}

class _GpxGoogleMapState extends State<GpxGoogleMap> {
  final Completer<GoogleMapController> _controller = Completer();

  var _loading = true;
  String? _error;

  final _polylines = <Polyline>{};
  final _markers = <Marker>{};
  List<LatLng> _track = const [];
  LatLngBounds? _bounds;

  // 直近ロードを識別するためのトークン（連打対策）
  int _loadToken = 0;

  // ★ カスタムマーカーアイコン（読み込み成功時に設定）
  BitmapDescriptor? _startIcon;
  BitmapDescriptor? _finishIcon;

  @override
  void initState() {
    super.initState();
    // 先にマーカーアイコンを読み込み、それからGPXをロード
    _loadMarkerIcons().whenComplete(_loadAndBuild);
  }

  @override
  void didUpdateWidget(covariant GpxGoogleMap oldWidget) {
    super.didUpdateWidget(oldWidget);
    // URL や表示条件が変わったら再構築
    if (oldWidget.gpxUrl != widget.gpxUrl ||
        oldWidget.showStartEndMarkers != widget.showStartEndMarkers ||
        oldWidget.strokeWidth != widget.strokeWidth) {
      _loadAndBuild();
    }
  }

  /// ★ アセット画像からカスタムマーカーを読み込む
  Future<void> _loadMarkerIcons() async {
    try {
      // 画像サイズの目安：64〜96 px 正方形（高解像度用に大きめでもOK）
      final start = await BitmapDescriptor.fromAssetImage(
        const ImageConfiguration(size: Size(64, 64)),
        'assets/map/flag_start.png',
      );
      final finish = await BitmapDescriptor.fromAssetImage(
        const ImageConfiguration(size: Size(64, 64)),
        'assets/map/flag_finish.png',
      );
      if (!mounted) return;
      setState(() {
        _startIcon = start;
        _finishIcon = finish;
      });
    } catch (_) {
      // 画像が無い・失敗したらフォールバック（デフォルトマーカー）
      if (!mounted) return;
      setState(() {
        _startIcon = BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueGreen);
        _finishIcon = BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueRed);
      });
    }
  }

  Future<void> _loadAndBuild() async {
    final myToken = ++_loadToken;

    setState(() {
      _loading = true;
      _error = null;
      _polylines.clear();
      _markers.clear();
      _track = const [];
      _bounds = null;
    });

    if (widget.gpxUrl.trim().isEmpty) {
      setState(() {
        _loading = false;
        _error = 'GPX URL が空です';
      });
      return;
    }

    try {
      // ---- GPX 取得（※CORS 設定のあるURLのみ成功します） ----
      final res = await http.get(Uri.parse(widget.gpxUrl));
      if (myToken != _loadToken) return; // 古いリクエストは破棄
      if (res.statusCode != 200) {
        throw Exception('HTTP ${res.statusCode}');
      }

      // ---- GPX 解析 ----
      final doc = xml.XmlDocument.parse(res.body);
      final pts = <LatLng>[];
      for (final e in doc.findAllElements('trkpt')) {
        final lat = double.tryParse(e.getAttribute('lat') ?? '');
        final lon = double.tryParse(e.getAttribute('lon') ?? '');
        if (lat != null && lon != null) {
          pts.add(LatLng(lat, lon));
        }
      }
      if (pts.length < 2) {
        throw Exception('GPX のトラックポイントが不足しています (${pts.length})');
      }
      if (myToken != _loadToken) return;

      _track = pts;

      // ---- ポリライン作成 ----
      _polylines.add(
        Polyline(
          polylineId: const PolylineId('gpx'),
          points: pts,
          color: Colors.blue,
          width: widget.strokeWidth,
        ),
      );

      // ---- Bounds 計算 ----
      _bounds = _computeBounds(pts);

      // ---- マーカー（カスタムアイコン使用、無ければフォールバック）----
      if (widget.showStartEndMarkers) {
        _markers
          ..add(Marker(
            markerId: const MarkerId('start'),
            position: pts.first,
            infoWindow: const InfoWindow(title: 'Start'),
            icon: _startIcon ?? BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueGreen),
          ))
          ..add(Marker(
            markerId: const MarkerId('finish'),
            position: pts.last,
            infoWindow: const InfoWindow(title: 'Finish'),
            icon: _finishIcon ?? BitmapDescriptor.defaultMarkerWithHue(BitmapDescriptor.hueRed),
          ));
      }

      if (mounted && myToken == _loadToken) {
        setState(() => _loading = false);

        // ---- マップ作成済みならフィット ----
        if (_controller.isCompleted && _bounds != null) {
          final c = await _controller.future;
          await _fitToBounds(c, _bounds!);
        }
      }
    } catch (e) {
      if (mounted && myToken == _loadToken) {
        setState(() {
          _loading = false;
          _error = 'GPX の読み込みに失敗しました: $e';
        });
      }
    }
  }

  LatLngBounds _computeBounds(List<LatLng> pts) {
    double minLat = pts.first.latitude, maxLat = pts.first.latitude;
    double minLng = pts.first.longitude, maxLng = pts.first.longitude;
    for (final p in pts.skip(1)) {
      if (p.latitude < minLat) minLat = p.latitude;
      if (p.latitude > maxLat) maxLat = p.latitude;
      if (p.longitude < minLng) minLng = p.longitude;
      if (p.longitude > maxLng) maxLng = p.longitude;
    }
    return LatLngBounds(
      southwest: LatLng(minLat, minLng),
      northeast: LatLng(maxLat, maxLng),
    );
  }

  Future<void> _fitToBounds(GoogleMapController c, LatLngBounds b) async {
    const padding = 40.0;
    await c.animateCamera(CameraUpdate.newLatLngBounds(b, padding));
  }

  @override
  Widget build(BuildContext context) {
    final initial = _track.isNotEmpty
        ? _track[_track.length ~/ 2]
        : const LatLng(35.681236, 139.767125); // 東京駅付近

    return SizedBox(
      height: widget.height,
      child: Stack(
        children: [
          GoogleMap(
            initialCameraPosition: CameraPosition(target: initial, zoom: 12),
            onMapCreated: (c) async {
              if (!_controller.isCompleted) _controller.complete(c);
              if (_bounds != null) {
                // 少し遅延してからフィット（Webでの初回描画対策）
                await Future.delayed(const Duration(milliseconds: 200));
                await _fitToBounds(c, _bounds!);
              }
            },
            polylines: _polylines,
            markers: _markers,
            myLocationEnabled: false,
            zoomControlsEnabled: true,
            mapToolbarEnabled: false,
            compassEnabled: true,
          ),

          if (_loading)
            const Positioned.fill(
              child: ColoredBox(
                color: Color(0x20FFFFFF),
                child: Center(child: CircularProgressIndicator()),
              ),
            ),

          if (_error != null)
            Positioned.fill(
              child: ColoredBox(
                color: const Color(0xBB000000),
                child: Center(
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        _error!,
                        textAlign: TextAlign.center,
                        style: const TextStyle(color: Colors.white),
                      ),
                      const SizedBox(height: 12),
                      ElevatedButton.icon(
                        onPressed: _loadAndBuild,
                        icon: const Icon(Icons.refresh),
                        label: const Text('再読み込み'),
                      ),
                    ],
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
