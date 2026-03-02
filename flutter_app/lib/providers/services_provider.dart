import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/api_client.dart';
import '../core/auth_provider.dart';
import '../core/constants.dart';
import '../models/service.dart';

/// Immutable state for the services list.
class ServicesState {
  final List<Service> services;
  final bool isLoading;
  final String? error;

  const ServicesState({
    this.services = const [],
    this.isLoading = false,
    this.error,
  });

  ServicesState copyWith({
    List<Service>? services,
    bool? isLoading,
    String? error,
  }) {
    return ServicesState(
      services: services ?? this.services,
      isLoading: isLoading ?? this.isLoading,
      error: error,
    );
  }
}

/// Manages CRUD operations for business services.
class ServicesNotifier extends StateNotifier<ServicesState> {
  final ApiClient _apiClient;
  final String Function() _getBusinessId;

  ServicesNotifier({
    required ApiClient apiClient,
    required String Function() getBusinessId,
  })  : _apiClient = apiClient,
        _getBusinessId = getBusinessId,
        super(const ServicesState());

  /// Fetch all services from the API.
  Future<void> fetchServices() async {
    final bid = _getBusinessId();
    if (bid.isEmpty) return;
    state = state.copyWith(isLoading: true, error: null);
    try {
      final response = await _apiClient.request(ApiPaths.services(bid));
      final data = response.data as List<dynamic>;
      final services =
          data.map((json) => Service.fromJson(json as Map<String, dynamic>)).toList();
      state = state.copyWith(services: services, isLoading: false);
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }

  /// Create a new service.
  Future<void> createService({
    required String name,
    required int durationMinutes,
    double? price,
  }) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final body = <String, dynamic>{
        'name': name,
        'duration_minutes': durationMinutes,
      };
      if (price != null) {
        body['price'] = price;
      }

      final response = await _apiClient.request(
        ApiPaths.services(_getBusinessId()),
        method: 'POST',
        data: body,
      );
      final created = Service.fromJson(response.data as Map<String, dynamic>);
      state = state.copyWith(
        services: [...state.services, created],
        isLoading: false,
      );
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }

  /// Update an existing service by [id].
  Future<void> updateService({
    required String id,
    String? name,
    int? durationMinutes,
    double? price,
    bool? isActive,
  }) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final body = <String, dynamic>{};
      if (name != null) body['name'] = name;
      if (durationMinutes != null) body['duration_minutes'] = durationMinutes;
      if (price != null) body['price'] = price;
      if (isActive != null) body['is_active'] = isActive;

      final response = await _apiClient.request(
        '/services/$id',
        method: 'PATCH',
        data: body,
      );
      final updated = Service.fromJson(response.data as Map<String, dynamic>);
      final updatedList = state.services
          .map((s) => s.id == id ? updated : s)
          .toList();
      state = state.copyWith(services: updatedList, isLoading: false);
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }

  /// Delete (soft-delete) a service by [id].
  Future<void> deleteService(String id) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      await _apiClient.request(
        '/services/$id',
        method: 'DELETE',
      );
      final updatedList = state.services.where((s) => s.id != id).toList();
      state = state.copyWith(services: updatedList, isLoading: false);
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }
}

final servicesNotifierProvider =
    StateNotifierProvider<ServicesNotifier, ServicesState>((ref) {
  final apiClient = ref.watch(apiClientProvider);
  return ServicesNotifier(
    apiClient: apiClient,
    getBusinessId: () =>
        ref.read(authNotifierProvider.notifier).businessId ?? '',
  );
});
