import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/api_client.dart';
import '../core/auth_provider.dart';
import '../core/constants.dart';
import '../models/schedule.dart';

/// Immutable state for the weekly schedule.
class SchedulesState {
  final List<ScheduleSlot> slots;
  final bool isLoading;
  final String? error;

  const SchedulesState({
    this.slots = const [],
    this.isLoading = false,
    this.error,
  });

  SchedulesState copyWith({
    List<ScheduleSlot>? slots,
    bool? isLoading,
    String? error,
  }) {
    return SchedulesState(
      slots: slots ?? this.slots,
      isLoading: isLoading ?? this.isLoading,
      error: error,
    );
  }
}

/// Manages the business weekly schedule (working hours per day).
class SchedulesNotifier extends StateNotifier<SchedulesState> {
  final ApiClient _apiClient;
  final String Function() _getBusinessId;

  SchedulesNotifier({
    required ApiClient apiClient,
    required String Function() getBusinessId,
  })  : _apiClient = apiClient,
        _getBusinessId = getBusinessId,
        super(const SchedulesState());

  /// Fetch the current schedule from the API.
  Future<void> fetchSchedule() async {
    final bid = _getBusinessId();
    if (bid.isEmpty) return;
    state = state.copyWith(isLoading: true, error: null);
    try {
      final response =
          await _apiClient.request(ApiPaths.schedules(bid));
      final data = response.data as List<dynamic>;
      final slots = data
          .map((json) => ScheduleSlot.fromJson(json as Map<String, dynamic>))
          .toList();
      state = state.copyWith(slots: slots, isLoading: false);
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }

  /// Replace the entire schedule with the given [slots].
  Future<void> saveSchedule(List<ScheduleSlot> slots) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final body = {
        'slots': slots.map((s) => s.toJson()).toList(),
      };
      await _apiClient.request(
        ApiPaths.schedules(_getBusinessId()),
        method: 'PUT',
        data: body,
      );
      state = state.copyWith(slots: slots, isLoading: false);
    } on ApiException catch (e) {
      state = state.copyWith(isLoading: false, error: e.message);
    }
  }

  /// Update a single slot locally (before saving).
  void updateSlotLocally(int dayOfWeek, ScheduleSlot updated) {
    final updatedSlots = state.slots.map((s) {
      return s.dayOfWeek == dayOfWeek ? updated : s;
    }).toList();

    // If no slot existed for this day, add it.
    if (!state.slots.any((s) => s.dayOfWeek == dayOfWeek)) {
      updatedSlots.add(updated);
    }

    state = state.copyWith(slots: updatedSlots);
  }
}

final schedulesNotifierProvider =
    StateNotifierProvider<SchedulesNotifier, SchedulesState>((ref) {
  final apiClient = ref.watch(apiClientProvider);
  return SchedulesNotifier(
    apiClient: apiClient,
    getBusinessId: () =>
        ref.read(authNotifierProvider.notifier).businessId ?? '',
  );
});
