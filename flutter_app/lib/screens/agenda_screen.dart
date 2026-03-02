import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

import '../providers/appointments_provider.dart';
import '../widgets/appointment_card.dart';

/// Main day agenda screen displaying appointments for the selected date.
/// Supports date navigation, pull-to-refresh, and WebSocket live updates.
class AgendaScreen extends ConsumerStatefulWidget {
  const AgendaScreen({super.key});

  @override
  ConsumerState<AgendaScreen> createState() => _AgendaScreenState();
}

class _AgendaScreenState extends ConsumerState<AgendaScreen> {
  static final _displayFormat = DateFormat("EEEE d 'de' MMMM", 'es');

  @override
  void initState() {
    super.initState();
    Future.microtask(() {
      ref
          .read(appointmentsProvider.notifier)
          .fetchForDate(ref.read(appointmentsProvider).selectedDate);
    });
  }

  void _changeDate(int days) {
    final current = ref.read(appointmentsProvider).selectedDate;
    final next = current.add(Duration(days: days));
    ref.read(appointmentsProvider.notifier).fetchForDate(next);
  }

  Future<void> _pickDate() async {
    final current = ref.read(appointmentsProvider).selectedDate;
    final picked = await showDatePicker(
      context: context,
      initialDate: current,
      firstDate: DateTime(2020),
      lastDate: DateTime(2030),
      locale: const Locale('es'),
    );
    if (picked != null) {
      ref.read(appointmentsProvider.notifier).fetchForDate(picked);
    }
  }

  Future<void> _onRefresh() async {
    final date = ref.read(appointmentsProvider).selectedDate;
    await ref.read(appointmentsProvider.notifier).fetchForDate(date);
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(appointmentsProvider);
    final dateLabel = _capitalize(_displayFormat.format(state.selectedDate));

    return Scaffold(
      appBar: AppBar(
        title: Text(dateLabel),
        centerTitle: true,
        leading: IconButton(
          icon: const Icon(Icons.chevron_left),
          tooltip: 'Dia anterior',
          onPressed: () => _changeDate(-1),
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.calendar_today),
            tooltip: 'Seleccionar fecha',
            onPressed: _pickDate,
          ),
          IconButton(
            icon: const Icon(Icons.chevron_right),
            tooltip: 'Dia siguiente',
            onPressed: () => _changeDate(1),
          ),
        ],
      ),
      body: _buildBody(state),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: () => context.push('/new-appointment'),
        icon: const Icon(Icons.add),
        label: const Text('Nueva cita'),
      ),
    );
  }

  Widget _buildBody(AppointmentsState state) {
    if (state.isLoading) {
      return const Center(child: CircularProgressIndicator());
    }

    if (state.error != null) {
      return Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.error_outline, size: 48, color: Colors.red),
              const SizedBox(height: 16),
              Text(
                state.error!,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 16),
              ),
              const SizedBox(height: 16),
              FilledButton(
                onPressed: _onRefresh,
                child: const Text('Reintentar'),
              ),
            ],
          ),
        ),
      );
    }

    if (state.appointments.isEmpty) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.event_busy, size: 64, color: Colors.grey[400]),
            const SizedBox(height: 16),
            Text(
              'No hay citas para este dia',
              style: TextStyle(
                fontSize: 16,
                color: Colors.grey[600],
              ),
            ),
          ],
        ),
      );
    }

    return RefreshIndicator(
      onRefresh: _onRefresh,
      child: ListView.builder(
        padding: const EdgeInsets.only(top: 8, bottom: 80),
        itemCount: state.appointments.length,
        itemBuilder: (context, index) {
          final appointment = state.appointments[index];
          return AppointmentCard(
            appointment: appointment,
            onComplete: (id) {
              ref.read(appointmentsProvider.notifier).completeAppointment(id);
            },
            onCancel: (id) {
              ref.read(appointmentsProvider.notifier).cancelAppointment(id);
            },
          );
        },
      ),
    );
  }

  String _capitalize(String text) {
    if (text.isEmpty) return text;
    return text[0].toUpperCase() + text.substring(1);
  }
}
