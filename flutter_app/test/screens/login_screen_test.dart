import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:cuadralo/core/api_client.dart';
import 'package:cuadralo/core/auth_provider.dart';
import 'package:cuadralo/core/constants.dart';
import 'package:cuadralo/screens/login_screen.dart';

void main() {
  /// Wraps [LoginScreen] with the minimum widget tree needed for testing.
  Widget buildTestWidget({
    List<Override> overrides = const [],
  }) {
    return ProviderScope(
      overrides: overrides,
      child: const MaterialApp(
        home: LoginScreen(),
      ),
    );
  }

  group('LoginScreen rendering', () {
    testWidgets('displays branding text and form fields', (tester) async {
      await tester.pumpWidget(buildTestWidget());

      expect(find.text(AppConstants.appName), findsOneWidget);
      expect(find.text('Iniciar sesion'), findsOneWidget);
      expect(find.text('Correo electronico'), findsOneWidget);
      expect(find.text('Contrasena'), findsOneWidget);
      expect(find.text('Entrar'), findsOneWidget);
    });

    testWidgets('email field accepts text input', (tester) async {
      await tester.pumpWidget(buildTestWidget());

      final emailField = find.widgetWithText(TextFormField, 'Correo electronico');
      await tester.enterText(emailField, 'test@example.com');

      expect(find.text('test@example.com'), findsOneWidget);
    });

    testWidgets('password field obscures text', (tester) async {
      await tester.pumpWidget(buildTestWidget());

      // In Flutter 3.41+, check obscureText via the underlying EditableText.
      final passwordField = find.widgetWithText(TextField, 'Contrasena');
      final widget = tester.widget<TextField>(passwordField);

      expect(widget.obscureText, isTrue);
    });
  });

  group('LoginScreen form validation', () {
    testWidgets('shows error when email is empty', (tester) async {
      await tester.pumpWidget(buildTestWidget());

      // Leave email empty, fill password.
      final passwordField = find.widgetWithText(TextFormField, 'Contrasena');
      await tester.enterText(passwordField, 'password123');

      // Tap login.
      await tester.tap(find.text('Entrar'));
      await tester.pumpAndSettle();

      expect(
        find.text('El correo electronico es obligatorio'),
        findsOneWidget,
      );
    });

    testWidgets('shows error when email format is invalid', (tester) async {
      await tester.pumpWidget(buildTestWidget());

      final emailField = find.widgetWithText(TextFormField, 'Correo electronico');
      await tester.enterText(emailField, 'not-an-email');

      final passwordField = find.widgetWithText(TextFormField, 'Contrasena');
      await tester.enterText(passwordField, 'password123');

      await tester.tap(find.text('Entrar'));
      await tester.pumpAndSettle();

      expect(
        find.text('Introduce un correo electronico valido'),
        findsOneWidget,
      );
    });

    testWidgets('shows error when password is empty', (tester) async {
      await tester.pumpWidget(buildTestWidget());

      final emailField = find.widgetWithText(TextFormField, 'Correo electronico');
      await tester.enterText(emailField, 'user@test.com');

      await tester.tap(find.text('Entrar'));
      await tester.pumpAndSettle();

      expect(find.text('La contrasena es obligatoria'), findsOneWidget);
    });

    testWidgets(
      'shows error when password is shorter than 6 characters',
      (tester) async {
        await tester.pumpWidget(buildTestWidget());

        final emailField =
            find.widgetWithText(TextFormField, 'Correo electronico');
        await tester.enterText(emailField, 'user@test.com');

        final passwordField =
            find.widgetWithText(TextFormField, 'Contrasena');
        await tester.enterText(passwordField, '12345');

        await tester.tap(find.text('Entrar'));
        await tester.pumpAndSettle();

        expect(
          find.text('La contrasena debe tener al menos 6 caracteres'),
          findsOneWidget,
        );
      },
    );

    testWidgets('no validation errors with valid inputs', (tester) async {
      // Override auth provider with a stub so the valid submission does not
      // trigger a real Dio request (which would leave a pending timer).
      await tester.pumpWidget(
        buildTestWidget(
          overrides: [
            authNotifierProvider.overrideWith(
              (_) => _StubAuthNotifier(AuthState.unauthenticated),
            ),
          ],
        ),
      );

      final emailField =
          find.widgetWithText(TextFormField, 'Correo electronico');
      await tester.enterText(emailField, 'user@test.com');

      final passwordField = find.widgetWithText(TextFormField, 'Contrasena');
      await tester.enterText(passwordField, 'password123');

      await tester.tap(find.text('Entrar'));
      await tester.pump();

      // None of the validation error messages should appear.
      expect(
        find.text('El correo electronico es obligatorio'),
        findsNothing,
      );
      expect(
        find.text('Introduce un correo electronico valido'),
        findsNothing,
      );
      expect(find.text('La contrasena es obligatoria'), findsNothing);
    });
  });

  group('LoginScreen auth state display', () {
    testWidgets(
      'shows loading indicator when auth state is loading',
      (tester) async {
        await tester.pumpWidget(
          buildTestWidget(
            overrides: [
              authNotifierProvider.overrideWith(
                (_) => _StubAuthNotifier(AuthState.loading),
              ),
            ],
          ),
        );

        expect(find.byType(CircularProgressIndicator), findsOneWidget);

        // The login button should be disabled (no "Entrar" text visible;
        // spinner is shown instead).
        final button = tester.widget<FilledButton>(find.byType(FilledButton));
        expect(button.onPressed, isNull);
      },
    );

    testWidgets('shows error message when auth state is error', (tester) async {
      final notifier = _StubAuthNotifier(AuthState.error)
        ..errorMessage = 'Credenciales incorrectas';

      await tester.pumpWidget(
        buildTestWidget(
          overrides: [
            authNotifierProvider.overrideWith((_) => notifier),
          ],
        ),
      );

      expect(find.text('Credenciales incorrectas'), findsOneWidget);
    });

    testWidgets(
      'does not show error container when state is unauthenticated',
      (tester) async {
        await tester.pumpWidget(
          buildTestWidget(
            overrides: [
              authNotifierProvider.overrideWith(
                (_) => _StubAuthNotifier(AuthState.unauthenticated),
              ),
            ],
          ),
        );

        // The "Entrar" button should be visible and enabled.
        expect(find.text('Entrar'), findsOneWidget);
        expect(find.byType(CircularProgressIndicator), findsNothing);
      },
    );
  });
}

/// A minimal stub for [AuthNotifier] that allows setting state directly
/// without depending on real API or storage implementations.
class _StubAuthNotifier extends AuthNotifier {
  _StubAuthNotifier(AuthState initialState)
      : super(
          apiClient: _NoOpApiClient(),
          storage: _NoOpStorage(),
        ) {
    state = initialState;
  }

  @override
  Future<void> login(String email, String password) async {}

  @override
  Future<void> logout() async {
    state = AuthState.unauthenticated;
  }

  @override
  Future<void> checkAuth() async {}

  @override
  Future<void> refreshToken() async {}
}

/// A no-op [ApiClient] used only to satisfy the constructor requirement.
class _NoOpApiClient extends ApiClient {
  _NoOpApiClient() : super(baseUrl: 'http://localhost');
}

/// A no-op storage implementation for test stubs.
class _NoOpStorage extends FlutterSecureStorage {
  const _NoOpStorage();

  @override
  Future<String?> read({
    required String key,
    IOSOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    MacOsOptions? mOptions,
    WindowsOptions? wOptions,
  }) async =>
      null;

  @override
  Future<void> write({
    required String key,
    required String? value,
    IOSOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    MacOsOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {}

  @override
  Future<void> delete({
    required String key,
    IOSOptions? iOptions,
    AndroidOptions? aOptions,
    LinuxOptions? lOptions,
    WebOptions? webOptions,
    MacOsOptions? mOptions,
    WindowsOptions? wOptions,
  }) async {}
}
