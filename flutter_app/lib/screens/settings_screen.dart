import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/constants.dart';
import '../models/schedule.dart';
import '../models/service.dart';
import '../providers/schedules_provider.dart';
import '../providers/services_provider.dart';

/// Settings screen with three tabs: Horarios, Servicios, Ajustes.
class SettingsScreen extends ConsumerStatefulWidget {
  const SettingsScreen({super.key});

  @override
  ConsumerState<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends ConsumerState<SettingsScreen>
    with TickerProviderStateMixin {
  late final TabController _tabController;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 3, vsync: this);
    Future.microtask(() {
      ref.read(schedulesNotifierProvider.notifier).fetchSchedule();
      ref.read(servicesNotifierProvider.notifier).fetchServices();
    });
  }

  @override
  void dispose() {
    _tabController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Configuracion'),
        bottom: TabBar(
          controller: _tabController,
          tabs: const [
            Tab(text: 'Horarios'),
            Tab(text: 'Servicios'),
            Tab(text: 'Ajustes'),
          ],
        ),
      ),
      body: TabBarView(
        controller: _tabController,
        children: const [
          _ScheduleTab(),
          _ServicesTab(),
          _BusinessSettingsTab(),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Schedule tab
// ---------------------------------------------------------------------------

class _ScheduleTab extends ConsumerStatefulWidget {
  const _ScheduleTab();

  @override
  ConsumerState<_ScheduleTab> createState() => _ScheduleTabState();
}

class _ScheduleTabState extends ConsumerState<_ScheduleTab> {
  /// Local working copy of slots, keyed by dayOfWeek (0-6).
  late Map<int, ScheduleSlot> _localSlots;
  bool _initialized = false;

  void _initFromState(SchedulesState schedulesState) {
    if (_initialized) return;
    _localSlots = {};
    for (final slot in schedulesState.slots) {
      _localSlots[slot.dayOfWeek] = slot;
    }
    // Fill missing days with defaults.
    for (var i = 0; i < 7; i++) {
      _localSlots.putIfAbsent(
        i,
        () => ScheduleSlot(
          dayOfWeek: i,
          startTime: '09:00',
          endTime: '18:00',
          isActive: false,
        ),
      );
    }
    _initialized = true;
  }

  Future<void> _pickTime(int day, {required bool isStart}) async {
    final current = _localSlots[day]!;
    final parts = (isStart ? current.startTime : current.endTime).split(':');
    final initial = TimeOfDay(
      hour: int.parse(parts[0]),
      minute: int.parse(parts[1]),
    );

    final picked = await showTimePicker(
      context: context,
      initialTime: initial,
      helpText: isStart ? 'Hora de inicio' : 'Hora de fin',
    );
    if (picked == null) return;

    final formatted =
        '${picked.hour.toString().padLeft(2, '0')}:${picked.minute.toString().padLeft(2, '0')}';

    setState(() {
      _localSlots[day] = current.copyWith(
        startTime: isStart ? formatted : null,
        endTime: isStart ? null : formatted,
      );
    });
  }

  Future<void> _save() async {
    final activeSlots = _localSlots.values.toList();
    await ref.read(schedulesNotifierProvider.notifier).saveSchedule(activeSlots);
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Horarios guardados')),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final schedulesState = ref.watch(schedulesNotifierProvider);
    _initFromState(schedulesState);

    if (schedulesState.isLoading && !_initialized) {
      return const Center(child: CircularProgressIndicator());
    }

    if (schedulesState.error != null) {
      return Center(
        child: Text(
          schedulesState.error!,
          style: const TextStyle(color: AppColors.error),
        ),
      );
    }

    return Column(
      children: [
        Expanded(
          child: ListView.builder(
            padding: const EdgeInsets.symmetric(vertical: 8),
            itemCount: 7,
            itemBuilder: (context, day) {
              final slot = _localSlots[day]!;
              return _ScheduleDayRow(
                slot: slot,
                onActiveChanged: (active) {
                  setState(() {
                    _localSlots[day] = slot.copyWith(isActive: active);
                  });
                },
                onPickStart: () => _pickTime(day, isStart: true),
                onPickEnd: () => _pickTime(day, isStart: false),
              );
            },
          ),
        ),
        Padding(
          padding: const EdgeInsets.all(16),
          child: SizedBox(
            width: double.infinity,
            height: 48,
            child: FilledButton(
              onPressed: schedulesState.isLoading ? null : _save,
              child: schedulesState.isLoading
                  ? const SizedBox(
                      width: 24,
                      height: 24,
                      child: CircularProgressIndicator(
                        strokeWidth: 2,
                        color: Colors.white,
                      ),
                    )
                  : const Text('Guardar horarios'),
            ),
          ),
        ),
      ],
    );
  }
}

class _ScheduleDayRow extends StatelessWidget {
  final ScheduleSlot slot;
  final ValueChanged<bool> onActiveChanged;
  final VoidCallback onPickStart;
  final VoidCallback onPickEnd;

  const _ScheduleDayRow({
    required this.slot,
    required this.onActiveChanged,
    required this.onPickStart,
    required this.onPickEnd,
  });

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
      child: Row(
        children: [
          SizedBox(
            width: 100,
            child: Text(
              slot.dayName,
              style: Theme.of(context).textTheme.bodyLarge,
            ),
          ),
          Switch(
            value: slot.isActive,
            onChanged: onActiveChanged,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: slot.isActive
                ? Row(
                    children: [
                      _TimeChip(
                        label: slot.startTime,
                        onTap: onPickStart,
                      ),
                      const Padding(
                        padding: EdgeInsets.symmetric(horizontal: 4),
                        child: Text('-'),
                      ),
                      _TimeChip(
                        label: slot.endTime,
                        onTap: onPickEnd,
                      ),
                    ],
                  )
                : Text(
                    'Cerrado',
                    style: TextStyle(color: Colors.grey[500]),
                  ),
          ),
        ],
      ),
    );
  }
}

class _TimeChip extends StatelessWidget {
  final String label;
  final VoidCallback onTap;

  const _TimeChip({required this.label, required this.onTap});

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(8),
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        decoration: BoxDecoration(
          border: Border.all(color: Colors.grey[400]!),
          borderRadius: BorderRadius.circular(8),
        ),
        child: Text(label),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Services tab
// ---------------------------------------------------------------------------

class _ServicesTab extends ConsumerWidget {
  const _ServicesTab();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final servicesState = ref.watch(servicesNotifierProvider);

    if (servicesState.isLoading && servicesState.services.isEmpty) {
      return const Center(child: CircularProgressIndicator());
    }

    if (servicesState.error != null && servicesState.services.isEmpty) {
      return Center(
        child: Text(
          servicesState.error!,
          style: const TextStyle(color: AppColors.error),
        ),
      );
    }

    return Stack(
      children: [
        servicesState.services.isEmpty
            ? const Center(
                child: Text(
                  'No hay servicios configurados',
                  style: TextStyle(fontSize: 16, color: Colors.grey),
                ),
              )
            : ListView.builder(
                padding: const EdgeInsets.only(bottom: 80),
                itemCount: servicesState.services.length,
                itemBuilder: (context, index) {
                  final service = servicesState.services[index];
                  return _ServiceTile(service: service);
                },
              ),
        Positioned(
          right: 16,
          bottom: 16,
          child: FloatingActionButton(
            onPressed: () => _showServiceDialog(context, ref),
            child: const Icon(Icons.add),
          ),
        ),
      ],
    );
  }

  void _showServiceDialog(BuildContext context, WidgetRef ref) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      builder: (context) => _ServiceFormSheet(ref: ref),
    );
  }
}

class _ServiceTile extends ConsumerWidget {
  final Service service;

  const _ServiceTile({required this.service});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final priceText = service.price != null
        ? '\u20AC${service.price!.toStringAsFixed(2)}'
        : 'Sin precio';

    return ListTile(
      title: Text(service.name),
      subtitle: Text('${service.durationMinutes} min  ·  $priceText'),
      trailing: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          IconButton(
            icon: const Icon(Icons.edit_outlined),
            tooltip: 'Editar',
            onPressed: () => _showEditDialog(context, ref),
          ),
          IconButton(
            icon: const Icon(Icons.delete_outline),
            tooltip: 'Eliminar',
            onPressed: () => _confirmDelete(context, ref),
          ),
        ],
      ),
    );
  }

  void _showEditDialog(BuildContext context, WidgetRef ref) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(16)),
      ),
      builder: (context) => _ServiceFormSheet(ref: ref, service: service),
    );
  }

  void _confirmDelete(BuildContext context, WidgetRef ref) {
    showDialog(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Eliminar servicio'),
        content: Text('¿Seguro que deseas eliminar "${service.name}"?'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const Text('Cancelar'),
          ),
          FilledButton(
            onPressed: () {
              ref.read(servicesNotifierProvider.notifier).deleteService(service.id);
              Navigator.pop(context);
            },
            style: FilledButton.styleFrom(
              backgroundColor: AppColors.error,
            ),
            child: const Text('Eliminar'),
          ),
        ],
      ),
    );
  }
}

class _ServiceFormSheet extends StatefulWidget {
  final WidgetRef ref;
  final Service? service;

  const _ServiceFormSheet({required this.ref, this.service});

  @override
  State<_ServiceFormSheet> createState() => _ServiceFormSheetState();
}

class _ServiceFormSheetState extends State<_ServiceFormSheet> {
  final _formKey = GlobalKey<FormState>();
  late final TextEditingController _nameController;
  late final TextEditingController _durationController;
  late final TextEditingController _priceController;

  bool get _isEditing => widget.service != null;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(text: widget.service?.name ?? '');
    _durationController = TextEditingController(
      text: widget.service?.durationMinutes.toString() ?? '',
    );
    _priceController = TextEditingController(
      text: widget.service?.price?.toStringAsFixed(2) ?? '',
    );
  }

  @override
  void dispose() {
    _nameController.dispose();
    _durationController.dispose();
    _priceController.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!(_formKey.currentState?.validate() ?? false)) return;

    final name = _nameController.text.trim();
    final duration = int.parse(_durationController.text.trim());
    final priceText = _priceController.text.trim();
    final price = priceText.isNotEmpty ? double.tryParse(priceText) : null;

    if (_isEditing) {
      await widget.ref.read(servicesNotifierProvider.notifier).updateService(
            id: widget.service!.id,
            name: name,
            durationMinutes: duration,
            price: price,
          );
    } else {
      await widget.ref.read(servicesNotifierProvider.notifier).createService(
            name: name,
            durationMinutes: duration,
            price: price,
          );
    }

    if (mounted) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final bottomInset = MediaQuery.of(context).viewInsets.bottom;

    return Padding(
      padding: EdgeInsets.fromLTRB(16, 24, 16, 16 + bottomInset),
      child: Form(
        key: _formKey,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              _isEditing ? 'Editar servicio' : 'Nuevo servicio',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 16),
            TextFormField(
              controller: _nameController,
              decoration: const InputDecoration(
                labelText: 'Nombre',
                border: OutlineInputBorder(),
              ),
              validator: (v) =>
                  (v == null || v.trim().isEmpty) ? 'El nombre es obligatorio' : null,
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _durationController,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(
                labelText: 'Duracion (minutos)',
                border: OutlineInputBorder(),
              ),
              validator: (v) {
                if (v == null || v.trim().isEmpty) return 'La duracion es obligatoria';
                if (int.tryParse(v.trim()) == null) return 'Introduce un numero valido';
                if (int.parse(v.trim()) <= 0) return 'Debe ser mayor a 0';
                return null;
              },
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _priceController,
              keyboardType: const TextInputType.numberWithOptions(decimal: true),
              decoration: const InputDecoration(
                labelText: 'Precio (opcional)',
                prefixText: '\u20AC ',
                border: OutlineInputBorder(),
              ),
              validator: (v) {
                if (v == null || v.trim().isEmpty) return null;
                if (double.tryParse(v.trim()) == null) {
                  return 'Introduce un precio valido';
                }
                return null;
              },
            ),
            const SizedBox(height: 24),
            SizedBox(
              height: 48,
              child: FilledButton(
                onPressed: _submit,
                child: Text(_isEditing ? 'Guardar' : 'Crear servicio'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Business settings tab
// ---------------------------------------------------------------------------

class _BusinessSettingsTab extends ConsumerStatefulWidget {
  const _BusinessSettingsTab();

  @override
  ConsumerState<_BusinessSettingsTab> createState() =>
      _BusinessSettingsTabState();
}

class _BusinessSettingsTabState extends ConsumerState<_BusinessSettingsTab> {
  double _reminderHours = 3;

  Future<void> _save() async {
    // TODO: integrate with backend settings endpoint when available.
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Ajustes guardados')),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Recordatorio: ${_reminderHours.round()} horas antes',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          Slider(
            value: _reminderHours,
            min: 1,
            max: 48,
            divisions: 47,
            label: '${_reminderHours.round()} h',
            onChanged: (value) => setState(() => _reminderHours = value),
          ),
          const SizedBox(height: 32),
          SizedBox(
            width: double.infinity,
            height: 48,
            child: FilledButton(
              onPressed: _save,
              child: const Text('Guardar ajustes'),
            ),
          ),
        ],
      ),
    );
  }
}
