import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, ElementRef, inject, input, output, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import type { Subscription } from 'rxjs';

import { localInput, resolveLocalTime } from '../../local-time';
import { AppointmentsApiService } from '../../services/appointments-api.service';
import type { Appointment, AppointmentInput } from '../../services/appointments-api.service';
import { cpfDigits, fieldLabels, maskCpf } from '../appointment-display';

const cpfPattern = /^[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}$/;
const nameValidators = [Validators.required, Validators.pattern(/\S/)];

const timeErrors = {
  invalid: 'Informe uma data e hora válidas.',
  nonexistent: 'Esse horário não existe no fuso do navegador. Escolha outro horário.',
  ambiguous: 'Esse horário ocorre duas vezes no fuso do navegador. Escolha outro horário.',
};

@Component({
  selector: 'bookflow-appointment-editor',
  imports: [ReactiveFormsModule],
  templateUrl: './appointment-editor.html',
})
export class AppointmentEditorComponent {
  private readonly api = inject(AppointmentsApiService);
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly destroyRef = inject(DestroyRef);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('editor');
  private request?: Subscription;
  private errorTimer?: ReturnType<typeof setTimeout>;

  readonly token = input.required<string>();
  readonly saved = output<string>();
  readonly stale = output<void>();
  readonly sessionExpired = output<void>();
  readonly editing = signal<Appointment | null>(null);
  readonly saving = signal(false);
  readonly errorMessage = signal('');

  readonly form = this.fb.group({
    clientName: ['', nameValidators],
    clientCpf: ['', [Validators.required, Validators.pattern(cpfPattern)]],
    email: ['', [Validators.required, Validators.email]],
    professionalName: ['', nameValidators],
    professionalCpf: ['', [Validators.required, Validators.pattern(cpfPattern)]],
    start: ['', Validators.required],
    end: ['', Validators.required],
  });

  constructor() {
    this.destroyRef.onDestroy(() => clearTimeout(this.errorTimer));
  }

  open(item: Appointment | null = null): void {
    this.clearError();
    this.editing.set(item);
    this.form.reset(item ? {
      clientName: item.client.name, clientCpf: maskCpf(item.client.cpf), email: item.client.email,
      professionalName: item.professional.name, professionalCpf: maskCpf(item.professional.cpf),
      start: localInput(item.starts_at), end: localInput(item.ends_at),
    } : {});
    this.dialog().nativeElement.showModal();
  }

  close(): void {
    if (!this.saving()) this.dialog().nativeElement.close();
  }

  reset(): void {
    this.request?.unsubscribe();
    this.request = undefined;
    this.saving.set(false);
    this.close();
    this.clearError();
    this.editing.set(null);
    this.form.reset();
  }

  clearError(): void {
    clearTimeout(this.errorTimer);
    this.errorMessage.set('');
  }

  private showError(message: string): void {
    clearTimeout(this.errorTimer);
    this.errorMessage.set(message);
    this.errorTimer = setTimeout(() => this.errorMessage.set(''), 3000);
  }

  formatCpf(input: HTMLInputElement, field: 'clientCpf' | 'professionalCpf'): void {
    const formatted = maskCpf(input.value);
    if (input.value === formatted) return;

    const cursor = maskCpf(input.value.slice(0, input.selectionStart ?? input.value.length)).length;
    this.form.controls[field].setValue(formatted);
    input.setSelectionRange(cursor, cursor);
  }

  save(): void {
    if (!this.token() || this.saving()) return;
    this.clearError();
    const existing = this.editing();
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      this.showError('Confira os campos obrigatórios e informe 11 dígitos em cada CPF.');
      return;
    }

    const fields = this.form.getRawValue();
    const start = resolveLocalTime(fields.start, existing?.starts_at);
    const end = resolveLocalTime(fields.end, existing?.ends_at);
    if ('error' in start) {
      this.showError('Início · ' + timeErrors[start.error]);
      return;
    }
    if ('error' in end) {
      this.showError('Término · ' + timeErrors[end.error]);
      return;
    }
    if (Date.parse(start.iso) < Date.now()) {
      this.showError('O início deve ser agora ou no futuro.');
      return;
    }

    const payload: AppointmentInput = {
      client: { name: fields.clientName.trim(), cpf: cpfDigits(fields.clientCpf), email: fields.email.trim() },
      professional: { name: fields.professionalName.trim(), cpf: cpfDigits(fields.professionalCpf) },
      starts_at: start.iso,
      ends_at: end.iso,
    };
    const request = existing
      ? this.api.update(this.token(), existing, payload)
      : this.api.create(this.token(), payload);

    this.saving.set(true);
    this.request = request.pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.close();
        this.saved.emit(existing ? 'Agendamento atualizado.' : 'Agendamento criado.');
      },
      error: (error: HttpErrorResponse) => {
        this.saving.set(false);
        if (error.status === 401) {
          this.sessionExpired.emit();
          return;
        }
        const response = error.error;
        const labels = Array.isArray(response?.fields)
          ? response.fields.map((field: string) => fieldLabels[field]).filter(Boolean)
          : [];
        const message = [404, 409, 412, 422].includes(error.status) && typeof response?.message === 'string'
          ? response.message : 'Não foi possível salvar. Tente novamente.';
        this.showError(labels.length ? message + ' Campos: ' + labels.join(', ') + '.' : message);
        if (error.status === 412) this.stale.emit();
      },
    });
  }
}
