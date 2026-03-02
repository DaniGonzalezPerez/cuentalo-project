import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/api_client.dart';
import '../core/auth_provider.dart';
import '../core/constants.dart';
import '../models/client.dart';

/// Immutable state for client search results.
class ClientsState {
  final List<Client> clients;
  final bool isLoading;
  final String? error;

  const ClientsState({
    this.clients = const [],
    this.isLoading = false,
    this.error,
  });

  ClientsState copyWith({
    List<Client>? clients,
    bool? isLoading,
    String? error,
    bool clearError = false,
  }) {
    return ClientsState(
      clients: clients ?? this.clients,
      isLoading: isLoading ?? this.isLoading,
      error: clearError ? null : (error ?? this.error),
    );
  }
}

/// Notifier that manages client search state.
class ClientsNotifier extends StateNotifier<ClientsState> {
  final ApiClient _apiClient;
  final String Function() _getBusinessId;

  ClientsNotifier({
    required ApiClient apiClient,
    required String Function() getBusinessId,
  })  : _apiClient = apiClient,
        _getBusinessId = getBusinessId,
        super(const ClientsState());

  /// Search clients by name or phone.
  Future<void> searchClients(String query) async {
    if (query.trim().isEmpty) {
      state = const ClientsState();
      return;
    }

    state = state.copyWith(isLoading: true, clearError: true);

    try {
      final response = await _apiClient.request<dynamic>(
        ApiPaths.clients(_getBusinessId()),
        queryParameters: {'search': query},
      );

      final data = response.data;
      final List<dynamic> items;
      if (data is List) {
        items = data;
      } else if (data is Map<String, dynamic> && data.containsKey('items')) {
        items = data['items'] as List<dynamic>;
      } else {
        items = [];
      }

      final clients = items
          .map((e) => Client.fromJson(e as Map<String, dynamic>))
          .toList();

      state = state.copyWith(clients: clients, isLoading: false);
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }

  /// Clear search results.
  void clear() {
    state = const ClientsState();
  }
}

// ---------------------------------------------------------------------------
// Riverpod provider
// ---------------------------------------------------------------------------

final clientsNotifierProvider =
    StateNotifierProvider<ClientsNotifier, ClientsState>((ref) {
  final apiClient = ref.watch(apiClientProvider);
  return ClientsNotifier(
    apiClient: apiClient,
    getBusinessId: () =>
        ref.read(authNotifierProvider.notifier).businessId ?? '',
  );
});
