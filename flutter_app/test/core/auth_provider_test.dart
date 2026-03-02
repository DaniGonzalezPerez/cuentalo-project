import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mockito/annotations.dart';
import 'package:mockito/mockito.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/auth_provider.dart';
import 'package:cuadralo/core/constants.dart';

@GenerateMocks([FlutterSecureStorage, ApiClient])
import 'auth_provider_test.mocks.dart';

void main() {
  late MockFlutterSecureStorage mockStorage;
  late MockApiClient mockApiClient;
  late AuthNotifier authNotifier;

  setUp(() {
    mockStorage = MockFlutterSecureStorage();
    mockApiClient = MockApiClient();

    // Allow the onForceLogout setter without failing.
    when(mockApiClient.onForceLogout = any).thenReturn(null);

    authNotifier = AuthNotifier(
      apiClient: mockApiClient,
      storage: mockStorage,
    );
  });

  group('AuthNotifier.login', () {
    test('sets state to authenticated on successful login', () async {
      when(mockApiClient.request(
        ApiPaths.login,
        method: 'POST',
        data: {'email': 'user@test.com', 'password': 'secret123'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: {
              'access_token': 'access-abc',
              'refresh_token': 'refresh-xyz',
            },
            statusCode: 200,
          ));

      when(mockStorage.write(key: anyNamed('key'), value: anyNamed('value')))
          .thenAnswer((_) async {});

      final states = <AuthState>[];
      authNotifier.addListener(states.add);

      await authNotifier.login('user@test.com', 'secret123');

      expect(states, contains(AuthState.loading));
      expect(authNotifier.state, AuthState.authenticated);
      expect(authNotifier.errorMessage, isNull);

      verify(mockStorage.write(
        key: AppConstants.tokenKey,
        value: 'access-abc',
      )).called(1);
      verify(mockStorage.write(
        key: AppConstants.refreshTokenKey,
        value: 'refresh-xyz',
      )).called(1);
    });

    test('sets state to error on ApiException', () async {
      when(mockApiClient.request(
        ApiPaths.login,
        method: 'POST',
        data: {'email': 'bad@test.com', 'password': 'wrong'},
      )).thenThrow(const ApiException(
        message: 'Credenciales incorrectas',
        statusCode: 401,
      ));

      await authNotifier.login('bad@test.com', 'wrong');

      expect(authNotifier.state, AuthState.error);
      expect(authNotifier.errorMessage, 'Credenciales incorrectas');
    });

    test('sets state to error when server returns no access_token', () async {
      when(mockApiClient.request(
        ApiPaths.login,
        method: 'POST',
        data: {'email': 'user@test.com', 'password': 'secret123'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: {'some_field': 'no token here'},
            statusCode: 200,
          ));

      await authNotifier.login('user@test.com', 'secret123');

      expect(authNotifier.state, AuthState.error);
      expect(authNotifier.errorMessage, 'Respuesta del servidor invalida');
    });
  });

  group('AuthNotifier.logout', () {
    test('clears tokens and sets state to unauthenticated', () async {
      when(mockStorage.delete(key: anyNamed('key')))
          .thenAnswer((_) async {});

      await authNotifier.logout();

      expect(authNotifier.state, AuthState.unauthenticated);
      expect(authNotifier.errorMessage, isNull);

      verify(mockStorage.delete(key: AppConstants.tokenKey)).called(1);
      verify(mockStorage.delete(key: AppConstants.refreshTokenKey)).called(1);
    });
  });

  group('AuthNotifier.checkAuth', () {
    test(
      'sets state to authenticated when token exists in storage',
      () async {
        when(mockStorage.read(key: AppConstants.tokenKey))
            .thenAnswer((_) async => 'stored-token');
        when(mockStorage.read(key: AppConstants.businessIdKey))
            .thenAnswer((_) async => 'biz-123');

        await authNotifier.checkAuth();

        expect(authNotifier.state, AuthState.authenticated);
        expect(authNotifier.businessId, 'biz-123');
      },
    );

    test(
      'sets state to unauthenticated when no token in storage',
      () async {
        when(mockStorage.read(key: AppConstants.tokenKey))
            .thenAnswer((_) async => null);

        await authNotifier.checkAuth();

        expect(authNotifier.state, AuthState.unauthenticated);
      },
    );

    test(
      'sets state to unauthenticated when token is empty string',
      () async {
        when(mockStorage.read(key: AppConstants.tokenKey))
            .thenAnswer((_) async => '');

        await authNotifier.checkAuth();

        expect(authNotifier.state, AuthState.unauthenticated);
      },
    );
  });

  group('AuthNotifier.refreshToken', () {
    test('updates stored token on successful refresh', () async {
      when(mockStorage.read(key: AppConstants.refreshTokenKey))
          .thenAnswer((_) async => 'old-refresh');

      when(mockApiClient.request(
        ApiPaths.refresh,
        method: 'POST',
        data: {'refresh_token': 'old-refresh'},
      )).thenAnswer((_) async => Response(
            requestOptions: RequestOptions(),
            data: {
              'access_token': 'new-access',
              'refresh_token': 'new-refresh',
            },
            statusCode: 200,
          ));

      when(mockStorage.write(key: anyNamed('key'), value: anyNamed('value')))
          .thenAnswer((_) async {});

      await authNotifier.refreshToken();

      expect(authNotifier.state, AuthState.authenticated);
      verify(mockStorage.write(
        key: AppConstants.tokenKey,
        value: 'new-access',
      )).called(1);
      verify(mockStorage.write(
        key: AppConstants.refreshTokenKey,
        value: 'new-refresh',
      )).called(1);
    });

    test('logs out when no refresh token is stored', () async {
      when(mockStorage.read(key: AppConstants.refreshTokenKey))
          .thenAnswer((_) async => null);
      when(mockStorage.delete(key: anyNamed('key')))
          .thenAnswer((_) async {});

      await authNotifier.refreshToken();

      expect(authNotifier.state, AuthState.unauthenticated);
    });

    test('logs out when refresh request fails', () async {
      when(mockStorage.read(key: AppConstants.refreshTokenKey))
          .thenAnswer((_) async => 'expired-refresh');

      when(mockApiClient.request(
        ApiPaths.refresh,
        method: 'POST',
        data: {'refresh_token': 'expired-refresh'},
      )).thenThrow(const ApiException(
        message: 'Refresh token expired',
        statusCode: 401,
      ));

      when(mockStorage.delete(key: anyNamed('key')))
          .thenAnswer((_) async {});

      await authNotifier.refreshToken();

      expect(authNotifier.state, AuthState.unauthenticated);
    });
  });
}
