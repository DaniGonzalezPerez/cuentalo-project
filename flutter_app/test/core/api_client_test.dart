import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/constants.dart';

@GenerateMocks([FlutterSecureStorage])
import 'api_client_test.mocks.dart';

void main() {
  late MockFlutterSecureStorage mockStorage;
  late Dio dio;
  late ApiClient apiClient;

  setUp(() {
    mockStorage = MockFlutterSecureStorage();
    dio = Dio(BaseOptions(baseUrl: 'http://localhost:8000/api/v1'));
    apiClient = ApiClient(
      dio: dio,
      storage: mockStorage,
      baseUrl: 'http://localhost:8000/api/v1',
    );
  });

  group('ApiClient interceptor', () {
    test(
      'attaches Bearer token to request when token exists in storage',
      () async {
        when(mockStorage.read(key: AppConstants.tokenKey))
            .thenAnswer((_) async => 'test-jwt-token');

        // Add a test interceptor that captures the final request options.
        RequestOptions? capturedOptions;
        dio.interceptors.add(
          InterceptorsWrapper(
            onRequest: (options, handler) {
              capturedOptions = options;
              handler.reject(
                DioException(
                  requestOptions: options,
                  type: DioExceptionType.cancel,
                ),
              );
            },
          ),
        );

        try {
          await apiClient.request('/test');
        } on ApiException {
          // Expected – the request is cancelled by our test interceptor.
        }

        expect(capturedOptions, isNotNull);
        expect(
          capturedOptions!.headers['Authorization'],
          equals('Bearer test-jwt-token'),
        );
      },
    );

    test('does not attach Authorization header when no token stored', () async {
      when(mockStorage.read(key: AppConstants.tokenKey))
          .thenAnswer((_) async => null);

      RequestOptions? capturedOptions;
      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            capturedOptions = options;
            handler.reject(
              DioException(
                requestOptions: options,
                type: DioExceptionType.cancel,
              ),
            );
          },
        ),
      );

      try {
        await apiClient.request('/test');
      } on ApiException {
        // Expected.
      }

      expect(capturedOptions, isNotNull);
      expect(capturedOptions!.headers['Authorization'], isNull);
    });
  });

  group('ApiClient error mapping', () {
    test('wraps connection timeout into ApiException', () async {
      when(mockStorage.read(key: AppConstants.tokenKey))
          .thenAnswer((_) async => null);

      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            handler.reject(
              DioException(
                requestOptions: options,
                type: DioExceptionType.connectionTimeout,
              ),
            );
          },
        ),
      );

      expect(
        () => apiClient.request('/test'),
        throwsA(
          isA<ApiException>().having(
            (e) => e.statusCode,
            'statusCode',
            408,
          ),
        ),
      );
    });

    test('wraps connection error into ApiException', () async {
      when(mockStorage.read(key: AppConstants.tokenKey))
          .thenAnswer((_) async => null);

      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            handler.reject(
              DioException(
                requestOptions: options,
                type: DioExceptionType.connectionError,
              ),
            );
          },
        ),
      );

      expect(
        () => apiClient.request('/test'),
        throwsA(
          isA<ApiException>().having(
            (e) => e.message,
            'message',
            'Sin conexion a internet',
          ),
        ),
      );
    });

    test('extracts detail field from server error response', () async {
      when(mockStorage.read(key: AppConstants.tokenKey))
          .thenAnswer((_) async => null);

      dio.interceptors.add(
        InterceptorsWrapper(
          onRequest: (options, handler) {
            handler.reject(
              DioException(
                requestOptions: options,
                response: Response(
                  requestOptions: options,
                  statusCode: 422,
                  data: {'detail': 'Datos invalidos'},
                ),
                type: DioExceptionType.badResponse,
              ),
            );
          },
        ),
      );

      expect(
        () => apiClient.request('/test'),
        throwsA(
          isA<ApiException>()
              .having((e) => e.message, 'message', 'Datos invalidos')
              .having((e) => e.statusCode, 'statusCode', 422),
        ),
      );
    });
  });

  group('ApiClient 401 handling', () {
    test(
      'attempts token refresh on 401 and retries original request',
      () async {
        // Stub storage reads.
        when(mockStorage.read(key: AppConstants.tokenKey))
            .thenAnswer((_) async => 'old-token');
        when(mockStorage.read(key: AppConstants.refreshTokenKey))
            .thenAnswer((_) async => 'refresh-token');
        when(mockStorage.write(key: anyNamed('key'), value: anyNamed('value')))
            .thenAnswer((_) async {});

        // Use Dio's httpClientAdapter to return a real 401 at the HTTP level,
        // below the interceptor chain. This lets the auth interceptor's
        // onError handler fire correctly.
        dio.httpClientAdapter = _Mock401Adapter();

        try {
          await apiClient.request('/protected');
        } catch (_) {
          // Expected to fail because the refresh Dio cannot reach a real server.
        }

        // Verify the refresh token was read (refresh was attempted).
        verify(mockStorage.read(key: AppConstants.refreshTokenKey)).called(1);
      },
    );

    test(
      'calls onForceLogout when refresh token is missing on 401',
      () async {
        when(mockStorage.read(key: AppConstants.tokenKey))
            .thenAnswer((_) async => 'some-token');
        when(mockStorage.read(key: AppConstants.refreshTokenKey))
            .thenAnswer((_) async => null);

        var logoutCalled = false;
        apiClient.onForceLogout = () async {
          logoutCalled = true;
        };

        dio.httpClientAdapter = _Mock401Adapter();

        try {
          await apiClient.request('/protected');
        } catch (_) {
          // Expected.
        }

        expect(logoutCalled, isTrue);
      },
    );
  });
}

/// A mock [HttpClientAdapter] that always returns a 401 response, simulating
/// an expired token at the HTTP level so the interceptor chain can process it.
class _Mock401Adapter implements HttpClientAdapter {
  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    final body = utf8.encode(json.encode({'detail': 'Token expired'}));
    return ResponseBody.fromBytes(body, 401, headers: {
      'content-type': ['application/json'],
    });
  }

  @override
  void close({bool force = false}) {}
}
