import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/auth_provider.dart';
import 'package:cuadralo/models/schedule.dart';
import 'package:cuadralo/models/service.dart';
import 'package:cuadralo/providers/schedules_provider.dart';
import 'package:cuadralo/providers/services_provider.dart';
import 'package:cuadralo/screens/settings_screen.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';

void main() {
  /// Wraps [SettingsScreen] with providers seeded to the given states.
  Widget buildTestWidget({
    ServicesState servicesState = const ServicesState(),
    SchedulesState schedulesState = const SchedulesState(),
  }) {
    return ProviderScope(
      overrides: [
        servicesNotifierProvider.overrideWith(
          (_) => _StubServicesNotifier(servicesState),
        ),
        schedulesNotifierProvider.overrideWith(
          (_) => _StubSchedulesNotifier(schedulesState),
        ),
      ],
      child: const MaterialApp(home: SettingsScreen()),
    );
  }

  group('SettingsScreen tabs', () {
    testWidgets('renders 3 tabs: Horarios, Servicios, Ajustes', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      expect(find.text('Horarios'), findsOneWidget);
      expect(find.text('Servicios'), findsOneWidget);
      expect(find.text('Ajustes'), findsOneWidget);
    });

    testWidgets('shows Configuracion title in app bar', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      expect(find.text('Configuracion'), findsOneWidget);
    });
  });

  group('SettingsScreen - Schedule tab', () {
    testWidgets('shows 7 day names in schedule tab', (tester) async {
      await tester.pumpWidget(buildTestWidget(
        schedulesState: SchedulesState(
          slots: List.generate(
            7,
            (i) => ScheduleSlot(
              dayOfWeek: i,
              startTime: '09:00',
              endTime: '18:00',
              isActive: i < 5,
            ),
          ),
        ),
      ));
      await tester.pumpAndSettle();

      for (final name in ScheduleSlot.dayNames) {
        expect(find.text(name), findsOneWidget);
      }
    });

    testWidgets('shows switches for each day', (tester) async {
      await tester.pumpWidget(buildTestWidget(
        schedulesState: SchedulesState(
          slots: List.generate(
            7,
            (i) => ScheduleSlot(
              dayOfWeek: i,
              startTime: '09:00',
              endTime: '18:00',
              isActive: true,
            ),
          ),
        ),
      ));
      await tester.pumpAndSettle();

      expect(find.byType(Switch), findsNWidgets(7));
    });

    testWidgets('shows Guardar horarios button', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      expect(find.text('Guardar horarios'), findsOneWidget);
    });

    testWidgets('shows Cerrado for inactive days', (tester) async {
      await tester.pumpWidget(buildTestWidget(
        schedulesState: SchedulesState(
          slots: List.generate(
            7,
            (i) => ScheduleSlot(
              dayOfWeek: i,
              startTime: '09:00',
              endTime: '18:00',
              isActive: false,
            ),
          ),
        ),
      ));
      await tester.pumpAndSettle();

      // All 7 days are inactive, each should show "Cerrado".
      expect(find.text('Cerrado'), findsNWidgets(7));
    });
  });

  group('SettingsScreen - Services tab', () {
    testWidgets('shows services list', (tester) async {
      await tester.pumpWidget(buildTestWidget(
        servicesState: ServicesState(
          services: [
            const Service(
              id: 's1',
              name: 'Corte',
              durationMinutes: 30,
              price: 15.0,
              createdAt: '2025-01-01',
            ),
            const Service(
              id: 's2',
              name: 'Tinte',
              durationMinutes: 60,
              price: 40.0,
              createdAt: '2025-01-02',
            ),
          ],
        ),
      ));
      await tester.pumpAndSettle();

      // Switch to Servicios tab.
      await tester.tap(find.text('Servicios'));
      await tester.pumpAndSettle();

      expect(find.text('Corte'), findsOneWidget);
      expect(find.text('Tinte'), findsOneWidget);
    });

    testWidgets('shows empty state when no services', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      await tester.tap(find.text('Servicios'));
      await tester.pumpAndSettle();

      expect(find.text('No hay servicios configurados'), findsOneWidget);
    });

    testWidgets('shows FAB to add service', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      await tester.tap(find.text('Servicios'));
      await tester.pumpAndSettle();

      expect(find.byType(FloatingActionButton), findsOneWidget);
    });

    testWidgets('tapping FAB opens bottom sheet with form', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      await tester.tap(find.text('Servicios'));
      await tester.pumpAndSettle();

      await tester.tap(find.byType(FloatingActionButton));
      await tester.pumpAndSettle();

      expect(find.text('Nuevo servicio'), findsOneWidget);
      expect(find.text('Nombre'), findsOneWidget);
      expect(find.text('Duracion (minutos)'), findsOneWidget);
      expect(find.text('Precio (opcional)'), findsOneWidget);
      expect(find.text('Crear servicio'), findsOneWidget);
    });

    testWidgets('delete button shows confirmation dialog', (tester) async {
      await tester.pumpWidget(buildTestWidget(
        servicesState: ServicesState(
          services: [
            const Service(
              id: 's1',
              name: 'Corte',
              durationMinutes: 30,
              price: 15.0,
              createdAt: '2025-01-01',
            ),
          ],
        ),
      ));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Servicios'));
      await tester.pumpAndSettle();

      // Tap delete icon.
      await tester.tap(find.byIcon(Icons.delete_outline));
      await tester.pumpAndSettle();

      expect(find.text('Eliminar servicio'), findsOneWidget);
      expect(
        find.textContaining('Seguro que deseas eliminar'),
        findsOneWidget,
      );
      expect(find.text('Cancelar'), findsOneWidget);
      expect(find.text('Eliminar'), findsOneWidget);
    });

    testWidgets('edit button opens bottom sheet with prefilled data',
        (tester) async {
      await tester.pumpWidget(buildTestWidget(
        servicesState: ServicesState(
          services: [
            const Service(
              id: 's1',
              name: 'Corte',
              durationMinutes: 30,
              price: 15.0,
              createdAt: '2025-01-01',
            ),
          ],
        ),
      ));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Servicios'));
      await tester.pumpAndSettle();

      await tester.tap(find.byIcon(Icons.edit_outlined));
      await tester.pumpAndSettle();

      expect(find.text('Editar servicio'), findsOneWidget);
      expect(find.text('Guardar'), findsOneWidget);
      // The form should have the existing values.
      expect(find.text('Corte'), findsWidgets);
    });
  });

  group('SettingsScreen - Ajustes tab', () {
    testWidgets('shows reminder slider and save button', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      await tester.tap(find.text('Ajustes'));
      await tester.pumpAndSettle();

      expect(find.byType(Slider), findsOneWidget);
      expect(find.textContaining('Recordatorio:'), findsOneWidget);
      expect(find.text('Guardar ajustes'), findsOneWidget);
    });

    testWidgets('default reminder is 3 hours', (tester) async {
      await tester.pumpWidget(buildTestWidget());
      await tester.pumpAndSettle();

      await tester.tap(find.text('Ajustes'));
      await tester.pumpAndSettle();

      expect(find.text('Recordatorio: 3 horas antes'), findsOneWidget);
    });
  });
}

// ---------------------------------------------------------------------------
// Stubs
// ---------------------------------------------------------------------------

class _StubServicesNotifier extends ServicesNotifier {
  _StubServicesNotifier(ServicesState initial)
      : super(apiClient: _NoOpApiClient()) {
    state = initial;
  }

  @override
  Future<void> fetchServices() async {}

  @override
  Future<void> createService({
    required String name,
    required int durationMinutes,
    double? price,
  }) async {}

  @override
  Future<void> updateService({
    required String id,
    String? name,
    int? durationMinutes,
    double? price,
    bool? isActive,
  }) async {}

  @override
  Future<void> deleteService(String id) async {
    state = state.copyWith(
      services: state.services.where((s) => s.id != id).toList(),
    );
  }
}

class _StubSchedulesNotifier extends SchedulesNotifier {
  _StubSchedulesNotifier(SchedulesState initial)
      : super(apiClient: _NoOpApiClient()) {
    state = initial;
  }

  @override
  Future<void> fetchSchedule() async {}

  @override
  Future<void> saveSchedule(List<ScheduleSlot> slots) async {}
}

class _NoOpApiClient extends ApiClient {
  _NoOpApiClient() : super(baseUrl: 'http://localhost');
}
