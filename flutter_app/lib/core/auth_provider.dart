import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'api_client.dart';
import 'constants.dart';

/// Possible states for the authentication flow.
enum AuthState {
  initial,
  loading,
  authenticated,
  unauthenticated,
  error,
}

/// State notifier that manages authentication lifecycle:
/// login, logout, token refresh, and startup validation.
class AuthNotifier extends StateNotifier<AuthState> {
  final ApiClient apiClient;
  final FlutterSecureStorage storage;
  String? errorMessage;
  String? businessId;

  AuthNotifier({
    required this.apiClient,
    FlutterSecureStorage? storage,
  })  : storage = storage ?? const FlutterSecureStorage(),
        super(AuthState.initial) {
    apiClient.onForceLogout = _forceLogout;
  }

  /// Authenticate with email and password.
  /// Stores both access and refresh tokens on success.
  Future<void> login(String email, String password) async {
    state = AuthState.loading;
    errorMessage = null;

    try {
      final response = await apiClient.request(
        ApiPaths.login,
        method: 'POST',
        data: {'email': email, 'password': password},
      );

      final data = response.data as Map<String, dynamic>;
      final accessToken = data['access_token'] as String?;
      final refreshToken = data['refresh_token'] as String?;

      if (accessToken == null) {
        errorMessage = 'Respuesta del servidor invalida';
        state = AuthState.error;
        return;
      }

      await storage.write(key: AppConstants.tokenKey, value: accessToken);
      if (refreshToken != null) {
        await storage.write(
          key: AppConstants.refreshTokenKey,
          value: refreshToken,
        );
      }

      final bid = data['business_id'] as String?;
      if (bid != null) {
        businessId = bid;
        await storage.write(key: AppConstants.businessIdKey, value: bid);
      }

      state = AuthState.authenticated;
    } on ApiException catch (e) {
      errorMessage = e.message;
      state = AuthState.error;
    }
  }

  /// Clear stored tokens and set state to unauthenticated.
  Future<void> logout() async {
    await storage.delete(key: AppConstants.tokenKey);
    await storage.delete(key: AppConstants.refreshTokenKey);
    await storage.delete(key: AppConstants.businessIdKey);
    errorMessage = null;
    businessId = null;
    state = AuthState.unauthenticated;
  }

  /// Check whether a valid token exists on app startup.
  /// Does not make a network call; simply checks storage.
  Future<void> checkAuth() async {
    state = AuthState.loading;
    final token = await storage.read(key: AppConstants.tokenKey);
    if (token != null && token.isNotEmpty) {
      businessId = await storage.read(key: AppConstants.businessIdKey);
      state = AuthState.authenticated;
    } else {
      state = AuthState.unauthenticated;
    }
  }

  /// Attempt to refresh the access token.
  /// Delegates the actual HTTP call to [ApiClient._tryRefreshToken] via a
  /// public refresh endpoint call.
  Future<void> refreshToken() async {
    final refreshToken = await storage.read(
      key: AppConstants.refreshTokenKey,
    );
    if (refreshToken == null) {
      await logout();
      return;
    }

    try {
      final response = await apiClient.request(
        ApiPaths.refresh,
        method: 'POST',
        data: {'refresh_token': refreshToken},
      );

      final data = response.data as Map<String, dynamic>;
      final newAccessToken = data['access_token'] as String?;
      final newRefreshToken = data['refresh_token'] as String?;

      if (newAccessToken == null) {
        await logout();
        return;
      }

      await storage.write(key: AppConstants.tokenKey, value: newAccessToken);
      if (newRefreshToken != null) {
        await storage.write(
          key: AppConstants.refreshTokenKey,
          value: newRefreshToken,
        );
      }
      state = AuthState.authenticated;
    } on ApiException {
      await logout();
    }
  }

  /// Callback wired to [ApiClient.onForceLogout] so the HTTP layer can
  /// trigger logout when token refresh fails.
  Future<void> _forceLogout() async {
    await logout();
  }
}

// ---------------------------------------------------------------------------
// Riverpod providers
// ---------------------------------------------------------------------------

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient();
});

final authNotifierProvider =
    StateNotifierProvider<AuthNotifier, AuthState>((ref) {
  final apiClient = ref.watch(apiClientProvider);
  return AuthNotifier(apiClient: apiClient);
});
