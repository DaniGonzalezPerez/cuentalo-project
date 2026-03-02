import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'auth_provider.dart';
import '../screens/agenda_screen.dart';
import '../screens/login_screen.dart';
import '../screens/new_appointment_screen.dart';
import '../screens/settings_screen.dart';

/// Provides the [GoRouter] instance wired to auth state for redirects.
final routerProvider = Provider<GoRouter>((ref) {
  final authState = ref.watch(authNotifierProvider);

  return GoRouter(
    initialLocation: '/',
    refreshListenable: _AuthStateListenable(ref),
    redirect: (context, state) {
      final isAuthenticated = authState == AuthState.authenticated;
      final isLoggingIn = state.matchedLocation == '/login';

      // Still loading – don't redirect yet.
      if (authState == AuthState.initial || authState == AuthState.loading) {
        return null;
      }

      if (!isAuthenticated && !isLoggingIn) {
        return '/login';
      }

      if (isAuthenticated && isLoggingIn) {
        return '/';
      }

      return null;
    },
    routes: [
      GoRoute(
        path: '/',
        builder: (context, state) => const AgendaScreen(),
      ),
      GoRoute(
        path: '/login',
        builder: (context, state) => const LoginScreen(),
      ),
      GoRoute(
        path: '/new-appointment',
        builder: (context, state) => const NewAppointmentScreen(),
      ),
      GoRoute(
        path: '/settings',
        builder: (context, state) => const SettingsScreen(),
      ),
    ],
  );
});

/// Adapter that converts Riverpod state changes into [ChangeNotifier]
/// notifications so [GoRouter.refreshListenable] triggers redirects.
class _AuthStateListenable extends ChangeNotifier {
  _AuthStateListenable(this._ref) {
    _ref.listen<AuthState>(authNotifierProvider, (_, __) {
      notifyListeners();
    });
  }

  final Ref _ref;
}
