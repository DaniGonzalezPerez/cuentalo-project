import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/auth_provider.dart';
import 'package:cuadralo/models/client.dart';
import 'package:cuadralo/models/service.dart';
import 'package:cuadralo/providers/clients_provider.dart';
import 'package:cuadralo/providers/services_provider.dart';
import 'package:cuadralo/screens/new_appointment_screen.dart';

// ---------------------------------------------------------------------------
// Stubs
// ---------------------------------------------------------------------------

class _NoOpApiClient extends ApiClient {
  _NoOpApiClient() : super(baseUrl: 'http://localhost');
}

class _StubAuthNotifier extends AuthNotifier {
  _StubAuthNotifier()
      : super(apiClient: _NoOpApiClient()) {
    businessId = 'test-business-id';
    state = AuthState.authenticated;
  }

  @override
  Future<void> login(String email, String password) async {}

  @override
  Future<void> logout() async {}

  @override
  Future<void> checkAuth() async {}

  @override
  Future<void> refreshToken() async {}
}

class _StubServicesNotifier extends ServicesNotifier {
  _StubServicesNotifier(ServicesState initial)
      : super(apiClient: _NoOpApiClient()) {
    state = initial;
  }

  @override
  Future<void> fetchServices() async {}
}

class _StubClientsNotifier extends ClientsNotifier {
  _StubClientsNotifier(ClientsState initial)
      : super(apiClient: _NoOpApiClient()) {
    state = initial;
  }

  String? lastQuery;

  @override
  Future<void> searchClients(String query) async {
    lastQuery = query;
  }

  @override
  void clear() {
    state = const ClientsState();
  }

  void setResults(List<Client> clients) {
    state = ClientsState(clients: clients);
  }
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

final _testServices = [
  const Service(
    id: 's1',
    name: 'Corte de pelo',
    durationMinutes: 30,
    price: 15.0,
    isActive: true,
    createdAt: '2025-01-01',
  ),
  const Service(
    id: 's2',
    name: 'Tinte',
    durationMinutes: 60,
    price: 40.0,
    isActive: true,
    createdAt: '2025-01-02',
  ),
  const Service(
    id: 's3',
    name: 'Inactivo',
    durationMinutes: 15,
    isActive: false,
    createdAt: '2025-01-03',
  ),
];

final _testClients = [
  const Client(
    id: 'c1',
    name: 'Maria Lopez',
    phone: '+34600111222',
    createdAt: '2025-01-01',
  ),
  const Client(
    id: 'c2',
    name: 'Carlos Ruiz',
    phone: null,
    createdAt: '2025-01-02',
  ),
];

Widget _buildTestWidget({
  required _StubServicesNotifier servicesNotifier,
  required _StubClientsNotifier clientsNotifier,
}) {
  return ProviderScope(
    overrides: [
      authNotifierProvider.overrideWith((_) => _StubAuthNotifier()),
      servicesNotifierProvider.overrideWith((_) => servicesNotifier),
      clientsNotifierProvider.overrideWith((_) => clientsNotifier),
    ],
    child: const MaterialApp(
      localizationsDelegates: [
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      supportedLocales: [Locale('es')],
      home: NewAppointmentScreen(),
    ),
  );
}

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

void main() {
  setUpAll(() async {
    await initializeDateFormatting('es');
  });

  group('NewAppointmentScreen sections', () {
    testWidgets('renders all form section titles', (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      expect(find.text('Cliente'), findsOneWidget);
      expect(find.text('Servicio'), findsOneWidget);
      expect(find.text('Fecha'), findsOneWidget);
      expect(find.text('Hora'), findsOneWidget);
    });

    testWidgets('renders app bar title Nueva cita', (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      expect(find.text('Nueva cita'), findsOneWidget);
    });
  });

  group('Client section', () {
    testWidgets('shows client search field', (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      expect(
        find.widgetWithText(TextField, 'Buscar por nombre o telefono'),
        findsOneWidget,
      );
    });

    testWidgets('shows Crear nuevo cliente button', (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      expect(find.text('Crear nuevo cliente'), findsOneWidget);
    });

    testWidgets('expands inline form when Crear nuevo cliente tapped',
        (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      // Tap Crear nuevo cliente.
      await tester.tap(find.text('Crear nuevo cliente'));
      await tester.pumpAndSettle();

      // Name and phone fields should appear.
      expect(
        find.widgetWithText(TextField, 'Nombre del cliente'),
        findsOneWidget,
      );
      expect(
        find.widgetWithText(TextField, 'Telefono (opcional)'),
        findsOneWidget,
      );
      // The toggle button should switch to "Buscar cliente existente".
      expect(find.text('Buscar cliente existente'), findsOneWidget);
    });

    testWidgets('shows search results when clients found', (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(
        ClientsState(clients: _testClients),
      );

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      expect(find.text('Maria Lopez'), findsOneWidget);
      expect(find.text('Carlos Ruiz'), findsOneWidget);
    });
  });

  group('Service section', () {
    testWidgets('shows service dropdown with active services', (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      // The dropdown should exist.
      expect(find.byType(DropdownButtonFormField<Service>), findsOneWidget);

      // Open the dropdown.
      await tester.tap(find.byType(DropdownButtonFormField<Service>));
      await tester.pumpAndSettle();

      // Should show active services (Corte de pelo, Tinte) but not inactive (Inactivo).
      expect(find.text('Corte de pelo (30 min - \u20AC15.00)'), findsWidgets);
      expect(find.text('Tinte (60 min - \u20AC40.00)'), findsWidgets);
    });
  });

  group('Date section', () {
    testWidgets('shows date picker on tap', (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      // Find the InkWell that wraps the date InputDecorator.
      final dateSectionInkWell = find.ancestor(
        of: find.text('Seleccionar fecha').first,
        matching: find.byType(InkWell),
      );
      await tester.ensureVisible(dateSectionInkWell.first);
      await tester.pumpAndSettle();
      await tester.tap(dateSectionInkWell.first);
      await tester.pumpAndSettle();

      // The date picker dialog should be visible (Spanish locale).
      expect(find.byType(DatePickerDialog), findsOneWidget);
    });
  });

  group('Time section', () {
    testWidgets('shows placeholder when date/service not selected',
        (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      expect(
        find.text('Selecciona servicio y fecha primero'),
        findsOneWidget,
      );
    });
  });

  group('Confirm button', () {
    testWidgets('confirm button is disabled when form incomplete',
        (tester) async {
      final servicesNotifier = _StubServicesNotifier(
        ServicesState(services: _testServices),
      );
      final clientsNotifier = _StubClientsNotifier(const ClientsState());

      await tester.pumpWidget(_buildTestWidget(
        servicesNotifier: servicesNotifier,
        clientsNotifier: clientsNotifier,
      ));
      await tester.pumpAndSettle();

      // The confirm button should be rendered but disabled.
      final button = tester.widget<FilledButton>(
        find.widgetWithText(FilledButton, 'Confirmar cita'),
      );
      expect(button.onPressed, isNull);
    });
  });
}
