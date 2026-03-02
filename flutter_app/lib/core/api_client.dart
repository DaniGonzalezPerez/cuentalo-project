import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'constants.dart';

/// Application-specific API exception wrapping Dio errors.
class ApiException implements Exception {
  final String message;
  final int? statusCode;
  final dynamic data;

  const ApiException({
    required this.message,
    this.statusCode,
    this.data,
  });

  @override
  String toString() => 'ApiException($statusCode): $message';
}

/// Thrown when authentication fails and the user must log in again.
class UnauthorizedException extends ApiException {
  const UnauthorizedException({String message = 'Sesion expirada'})
      : super(message: message, statusCode: 401);
}

/// Callback invoked when a token refresh fails and the user should be
/// logged out. This avoids a circular dependency between [ApiClient]
/// and [AuthNotifier].
typedef OnForceLogout = Future<void> Function();

/// HTTP client wrapper around [Dio] with JWT interceptor and error handling.
class ApiClient {
  final Dio dio;
  final FlutterSecureStorage storage;
  OnForceLogout? onForceLogout;

  ApiClient({
    Dio? dio,
    FlutterSecureStorage? storage,
    String? baseUrl,
  })  : dio = dio ?? Dio(),
        storage = storage ?? const FlutterSecureStorage() {
    this.dio.options
      ..baseUrl = baseUrl ?? AppConstants.apiBaseUrl
      ..connectTimeout = AppConstants.connectionTimeout
      ..receiveTimeout = AppConstants.receiveTimeout
      ..headers = {
        'Content-Type': 'application/json',
        'Accept': 'application/json',
      };

    this.dio.interceptors.add(_authInterceptor());
  }

  /// Interceptor that attaches the JWT bearer token to every request and
  /// handles automatic token refresh on 401 responses.
  Interceptor _authInterceptor() {
    return InterceptorsWrapper(
      onRequest: (options, handler) async {
        final token = await storage.read(key: AppConstants.tokenKey);
        if (token != null) {
          options.headers['Authorization'] = 'Bearer $token';
        }
        handler.next(options);
      },
      onError: (error, handler) async {
        if (error.response?.statusCode == 401) {
          final refreshed = await _tryRefreshToken();
          if (refreshed) {
            // Retry the original request with the new token.
            final token = await storage.read(key: AppConstants.tokenKey);
            error.requestOptions.headers['Authorization'] = 'Bearer $token';
            try {
              final response = await dio.fetch(error.requestOptions);
              return handler.resolve(response);
            } on DioException catch (retryError) {
              return handler.reject(retryError);
            }
          } else {
            await onForceLogout?.call();
            return handler.reject(
              DioException(
                requestOptions: error.requestOptions,
                error: const UnauthorizedException(),
                type: DioExceptionType.unknown,
              ),
            );
          }
        }
        handler.next(error);
      },
    );
  }

  /// Attempts to refresh the access token using the stored refresh token.
  /// Returns `true` if the refresh succeeded.
  Future<bool> _tryRefreshToken() async {
    final refreshToken = await storage.read(
      key: AppConstants.refreshTokenKey,
    );
    if (refreshToken == null) return false;

    try {
      // Use a separate Dio instance to avoid interceptor recursion.
      final refreshDio = Dio(BaseOptions(baseUrl: dio.options.baseUrl));
      final response = await refreshDio.post(
        ApiPaths.refresh,
        data: {'refresh_token': refreshToken},
      );

      final newAccessToken = response.data['access_token'] as String?;
      final newRefreshToken = response.data['refresh_token'] as String?;

      if (newAccessToken == null) return false;

      await storage.write(
        key: AppConstants.tokenKey,
        value: newAccessToken,
      );
      if (newRefreshToken != null) {
        await storage.write(
          key: AppConstants.refreshTokenKey,
          value: newRefreshToken,
        );
      }
      return true;
    } on DioException {
      return false;
    }
  }

  /// Wraps a Dio call and converts [DioException] into [ApiException].
  Future<Response<T>> request<T>(
    String path, {
    String method = 'GET',
    dynamic data,
    Map<String, dynamic>? queryParameters,
  }) async {
    try {
      return await dio.request<T>(
        path,
        data: data,
        queryParameters: queryParameters,
        options: Options(method: method),
      );
    } on DioException catch (e) {
      throw _mapDioException(e);
    }
  }

  ApiException _mapDioException(DioException e) {
    final statusCode = e.response?.statusCode;
    final responseData = e.response?.data;

    if (e.error is ApiException) {
      return e.error as ApiException;
    }

    switch (e.type) {
      case DioExceptionType.connectionTimeout:
      case DioExceptionType.sendTimeout:
      case DioExceptionType.receiveTimeout:
        return const ApiException(
          message: 'Tiempo de conexion agotado',
          statusCode: 408,
        );
      case DioExceptionType.connectionError:
        return const ApiException(
          message: 'Sin conexion a internet',
        );
      default:
        return ApiException(
          message: responseData?['detail']?.toString() ??
              e.message ??
              'Error desconocido',
          statusCode: statusCode,
          data: responseData,
        );
    }
  }
}
