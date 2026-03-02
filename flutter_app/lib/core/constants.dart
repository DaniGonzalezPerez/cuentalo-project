import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter/material.dart';

abstract final class AppConstants {
  static const String appName = 'Cuadralo';

  /// Android emulator uses 10.0.2.2 to reach host; web uses the current origin
  /// so the app works from any IP (routed through nginx /api/ proxy).
  static String get apiBaseUrl => kIsWeb
      ? '${Uri.base.origin}/api/v1'
      : 'http://10.0.2.2:8000/api/v1';

  static const String tokenKey = 'access_token';
  static const String refreshTokenKey = 'refresh_token';
  static const String businessIdKey = 'business_id';

  static const Duration connectionTimeout = Duration(seconds: 15);
  static const Duration receiveTimeout = Duration(seconds: 15);
}

abstract final class AppColors {
  static const Color primary = Color(0xFF1565C0);
  static const Color primaryLight = Color(0xFF5E92F3);
  static const Color primaryDark = Color(0xFF003C8F);
  static const Color secondary = Color(0xFF26A69A);
  static const Color error = Color(0xFFD32F2F);
  static const Color surface = Color(0xFFFAFAFA);
  static const Color onPrimary = Colors.white;
}

abstract final class ApiPaths {
  static const String login = '/auth/login';
  static const String refresh = '/auth/refresh';
  static String clients(String businessId) =>
      '/business/$businessId/clients';

  /// Returns the services path for a given [businessId].
  static String services(String businessId) =>
      '/business/$businessId/services';

  /// Returns the schedules path for a given [businessId].
  static String schedules(String businessId) =>
      '/business/$businessId/schedules';

  /// Returns the appointments path for a given [businessId].
  static String appointments(String businessId) =>
      '/business/$businessId/appointments';

  /// Returns the availability path for a given [businessId].
  static String availability(String businessId) =>
      '/business/$businessId/availability';
}
