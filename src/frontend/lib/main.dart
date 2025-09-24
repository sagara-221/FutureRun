import 'package:flutter/material.dart';
import 'pages/marathon_strategy_page.dart';

void main() => runApp(const MarathonApp());

class MarathonApp extends StatelessWidget {
  const MarathonApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Future Run',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        // ★アプリ共通の既定フォント
        fontFamily: 'NotoSansJP',
        fontFamilyFallback: const [
          'Noto Sans', 'Hiragino Kaku Gothic ProN', 'Yu Gothic UI', 'Meiryo'
        ],
        colorScheme: ColorScheme.fromSeed(seedColor: Colors.indigo),
        scaffoldBackgroundColor: const Color(0xFFEFF4FF),
        inputDecorationTheme: const InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          border: OutlineInputBorder(
            borderRadius: BorderRadius.all(Radius.circular(12)),
          ),
          contentPadding: EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        ),
      ),
      home: const DefaultTextStyle(
        style: TextStyle(), // 基本スタイル（必要ならここに色やサイズを指定可）
        textHeightBehavior: TextHeightBehavior(
          applyHeightToFirstAscent: false,
          applyHeightToLastDescent: false,
        ),
        child: MarathonStrategyPage(),
      ),
    );
  }
}
