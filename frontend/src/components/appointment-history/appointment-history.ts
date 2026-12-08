import { HttpErrorResponse } from '@angular/common/http';
import { Component, DestroyRef, ElementRef, inject, input, output, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import type { Subscription } from 'rxjs';

import { AppointmentsApiService } from '../../services/appointments-api.service';
import type { Appointment, AppointmentHistoryEvent } from '../../services/appointments-api.service';
import { fieldLabels, historyDate, historyOperations } from '../appointment-display';

const historyPageSize = 5;

@Component({
  selector: 'bookflow-appointment-history',
  templateUrl: './appointment-history.html',
})
export class AppointmentHistoryComponent {
  private readonly api = inject(AppointmentsApiService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('historyDialog');
  private historyRequest?: Subscription;
  private historyAppointmentId: string | null = null;
  private historyPage = 0;

  readonly token = input.required<string>();
  readonly sessionExpired = output<void>();
  readonly history = signal<AppointmentHistoryEvent[]>([]);
  readonly historyLoading = signal(false);
  readonly historyHasMore = signal(false);
  readonly historyError = signal('');
  readonly historyClient = signal('');
  readonly historyOperations = historyOperations;

  open(appointment: Appointment): void {
    this.clearHistory();
    this.historyAppointmentId = appointment.id;
    this.historyHasMore.set(true);
    this.historyClient.set(appointment.client.name);
    this.dialog().nativeElement.showModal();
    this.loadHistory();
  }

  scrollHistory(container: HTMLElement): void {
    const remaining = container.scrollHeight - container.scrollTop - container.clientHeight;
    if (remaining <= 32 && !this.historyError()) this.loadHistory();
  }

  loadHistory(): void {
    const id = this.historyAppointmentId;
    if (!id || this.historyLoading() || !this.historyHasMore()) return;
    this.historyLoading.set(true);
    this.historyError.set('');
    const page = this.historyPage + 1;
    this.historyRequest = this.api.history(this.token(), page, historyPageSize, id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: result => {
        this.history.update(events => {
          const existingIds = new Set(events.map(event => event.id));
          return [...events, ...result.items.filter(event => !existingIds.has(event.id))];
        });
        this.historyPage = result.page;
        this.historyHasMore.set(result.page < result.total_pages);
        this.historyLoading.set(false);
      },
      error: (error: HttpErrorResponse) => {
        this.historyLoading.set(false);
        if (error.status === 401) {
          this.sessionExpired.emit();
          return;
        }
        this.historyError.set('Não foi possível carregar o histórico.');
      },
    });
  }

  clearHistory(): void {
    this.historyRequest?.unsubscribe();
    this.historyRequest = undefined;
    this.historyAppointmentId = null;
    this.historyPage = 0;
    this.history.set([]);
    this.historyLoading.set(false);
    this.historyHasMore.set(false);
    this.historyError.set('');
    this.historyClient.set('');
  }

  historyLabel(field: string): string { return fieldLabels[field] ?? field; }
  readonly historyDate = historyDate;
  historyValue(field: string, value: string): string {
    return field === 'starts_at' || field === 'ends_at' ? this.historyDate(value) : value;
  }
}
