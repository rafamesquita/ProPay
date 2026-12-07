import { HttpErrorResponse } from '@angular/common/http';
import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, DestroyRef, effect, ElementRef, inject, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { catchError, debounceTime, EMPTY, Observable, Subject, Subscription, switchMap, tap } from 'rxjs';

import { AppointmentsApiService } from '../../services/appointments-api.service';
import type { Appointment, AppointmentHistoryEvent, Page } from '../../services/appointments-api.service';
import { historyDate, historyOperations, maskCpf } from '../appointment-display';
import { AppointmentEditorComponent } from '../appointment-editor/appointment-editor';
import { AppointmentHistoryComponent } from '../appointment-history/appointment-history';

type AgendaTab = 'appointments' | 'history';
type AgendaItem = Appointment | AppointmentHistoryEvent;

const emptyPage: Page<AgendaItem> = { items: [], page: 1, page_size: 1, total: 0, total_pages: 0 };
const emptyFilters = { q: '', date: '' };
const dayFormat = new Intl.DateTimeFormat('pt-BR', {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
});
const compactDay = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short' });
const clockFormat = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' });

@Component({
  selector: 'bookflow-root',
  imports: [AppointmentEditorComponent, AppointmentHistoryComponent, NgTemplateOutlet, ReactiveFormsModule],
  templateUrl: './agenda.html',
})
export class AgendaComponent {
  private readonly api = inject(AppointmentsApiService);
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly destroyRef = inject(DestroyRef);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly token = signal('');
  private readonly editor = viewChild(AppointmentEditorComponent);
  private readonly appointmentHistory = viewChild(AppointmentHistoryComponent);
  private readonly schedule = viewChild<ElementRef<HTMLElement>>('schedule');
  private readonly pageRequests = new Subject<number | null>();
  private writeRequest?: Subscription;
  private readonly appliedFilters = signal(emptyFilters);
  private readonly zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  private requestedPage = 1;
  private pageSize = 1;

  readonly unlocked = computed(() => Boolean(this.token()));
  readonly checkingAccess = signal(false);
  readonly accessError = signal('');
  readonly activeTab = signal<AgendaTab>('appointments');
  readonly pagination = signal(emptyPage);
  readonly appointments = computed(() => this.pagination().items.filter(item => 'client' in item));
  readonly historyEvents = computed(() => this.pagination().items.filter(item => 'operation' in item));
  readonly selectedHistoryEvent = signal<AppointmentHistoryEvent | null>(null);
  readonly loading = signal(false);
  readonly listError = signal('');
  readonly toast = signal<{ message: string; kind: 'success' | 'error'; target: 'page' | 'delete' } | null>(null);
  private toastTimer?: ReturnType<typeof setTimeout>;
  readonly pendingDelete = signal<Appointment | null>(null);
  readonly deleting = signal(false);
  readonly historyOperations = historyOperations;
  readonly today = dayFormat.format(new Date());
  readonly filterForm = this.fb.group(emptyFilters);
  readonly filtering = computed(() => Boolean(this.appliedFilters().q || this.appliedFilters().date));

  constructor() {
    this.destroyRef.onDestroy(() => clearTimeout(this.toastTimer));
    this.pageRequests.pipe(
      switchMap(page => page === null ? EMPTY : this.requestPage(page)),
      takeUntilDestroyed(),
    ).subscribe();
    this.filterForm.valueChanges.pipe(debounceTime(250), takeUntilDestroyed())
      .subscribe(() => this.applyFilters());

    effect(onCleanup => {
      this.activeTab();
      const panel = this.schedule()?.nativeElement;
      if (!panel) return;
      const table = panel.querySelector<HTMLElement>('.table-wrap')!;
      const header = panel.querySelector<HTMLElement>('thead')!;
      const pager = panel.querySelector<HTMLElement>('.pagination')!;
      const rowMeasure = panel.querySelector<HTMLElement>('.row-measure')!;
      const measure = () => {
        const rowHeight = rowMeasure.getBoundingClientRect().height;
        if (!rowHeight) return;
        const tableTop = table.getBoundingClientRect().top + window.scrollY;
        const available = document.documentElement.clientHeight - tableTop
          - header.getBoundingClientRect().height - pager.getBoundingClientRect().height
          - (table.offsetHeight - table.clientHeight) - 4;
        const size = Math.max(1, Math.min(100, Math.floor(available / rowHeight)));
        if (size === this.pageSize) return;
        const firstItem = (this.requestedPage - 1) * this.pageSize;
        this.pageSize = size;
        this.load(Math.floor(firstItem / size) + 1);
      };
      const observer = new ResizeObserver(measure);
      for (const element of [header, pager, rowMeasure, ...Array.from(document.querySelectorAll('.topbar, .intro, .toolbar'))]) {
        observer.observe(element);
      }
      window.addEventListener('resize', measure);
      onCleanup(() => {
        observer.disconnect();
        window.removeEventListener('resize', measure);
      });
    });
  }

  unlock(input: HTMLInputElement): void {
    const token = input.value.trim();
    if (!token || this.checkingAccess()) return;
    input.value = '';
    this.accessError.set('');
    this.checkingAccess.set(true);
    this.list(token, 1).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: result => {
        this.pagination.set(result);
        this.token.set(token);
        this.checkingAccess.set(false);
      },
      error: (error: HttpErrorResponse) => {
        this.checkingAccess.set(false);
        if (error.status === 401) {
          this.accessError.set('Token inválido. Confira o valor e tente novamente.');
        } else if (error.status === 503) {
          this.accessError.set('O acesso à agenda está indisponível no momento.');
        } else {
          this.accessError.set('Não foi possível acessar a agenda. Tente novamente.');
        }
      },
    });
  }

  lock(message = ''): void {
    this.pageRequests.next(null);
    this.writeRequest?.unsubscribe();
    this.editor()?.reset();
    this.appointmentHistory()?.clearHistory();
    this.activeTab.set('appointments');
    this.selectedHistoryEvent.set(null);
    this.host.nativeElement.querySelectorAll<HTMLDialogElement>('dialog[open]').forEach(dialog => dialog.close());
    this.pendingDelete.set(null);
    this.deleting.set(false);
    this.dismissToast();
    this.token.set('');
    this.filterForm.reset(emptyFilters, { emitEvent: false });
    this.appliedFilters.set(emptyFilters);
    this.pagination.set(emptyPage);
    this.requestedPage = 1;
    this.pageSize = 1;
    this.loading.set(false);
    this.listError.set('');
    this.accessError.set(message);
  }

  clearFilters(): void {
    this.filterForm.reset(emptyFilters, { emitEvent: false });
    this.applyFilters();
  }

  load(page = this.requestedPage): void {
    if (!this.unlocked()) return;
    this.requestedPage = page;
    this.pageRequests.next(page);
  }

  selectTab(tab: AgendaTab): void {
    if (tab === this.activeTab()) return;
    this.activeTab.set(tab);
    this.pagination.set(emptyPage);
    this.load(1);
  }

  openHistoryDetails(dialog: HTMLDialogElement, event: AppointmentHistoryEvent): void {
    this.selectedHistoryEvent.set(event);
    dialog.showModal();
  }

  confirmDelete(dialog: HTMLDialogElement, item: Appointment): void {
    this.pendingDelete.set(item);
    dialog.showModal();
  }

  dismissDeleteToast(): void {
    if (this.toast()?.target === 'delete') this.dismissToast();
  }

  appointmentSaved(message: string): void {
    this.showToast('success', message);
    this.load();
  }

  sessionExpired(showToast = false): void {
    this.lock('O token mudou. Informe o novo valor para continuar.');
    if (showToast) this.showToast('error', 'Sessão expirada. Informe o token novamente.');
  }

  readonly displayCpf = maskCpf;
  readonly historyDate = historyDate;

  dismissToast(): void {
    clearTimeout(this.toastTimer);
    this.toast.set(null);
  }

  private showToast(kind: 'success' | 'error', message: string, target: 'page' | 'delete' = 'page'): void {
    clearTimeout(this.toastTimer);
    this.toast.set({ kind, message, target });
    this.toastTimer = setTimeout(() => this.toast.set(null), 3000);
  }

  deleteAppointment(dialog: HTMLDialogElement): void {
    const item = this.pendingDelete();
    if (!this.unlocked() || !item || this.deleting()) return;

    this.deleting.set(true);
    this.dismissToast();
    this.writeRequest = this.api.delete(this.token(), item.id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => this.finishDeletion(dialog, 'Agendamento excluído.'),
      error: (error: HttpErrorResponse) => {
        if (error.status === 404) {
          this.finishDeletion(dialog, 'O agendamento já havia sido removido.');
          return;
        }
        this.deleting.set(false);
        if (error.status === 401) {
          dialog.close();
          this.sessionExpired(true);
          return;
        }
        this.showToast('error', 'Não foi possível excluir o agendamento. Tente novamente.', 'delete');
      },
    });
  }

  private finishDeletion(dialog: HTMLDialogElement, message: string): void {
    this.deleting.set(false);
    dialog.close();
    this.showToast('success', message);
    this.load();
  }

  time(value: string): string {
    return clockFormat.format(new Date(value));
  }

  date(value: string): string {
    return compactDay.format(new Date(value));
  }

  private applyFilters(): void {
    const { q, date } = this.filterForm.getRawValue();
    const query = q.trim();
    const current = this.appliedFilters();
    if (current.q === query && current.date === date) return;
    this.appliedFilters.set({ q: query, date });
    if (this.activeTab() === 'appointments') this.load(1);
  }

  private list(token: string, page: number) {
    return this.api.list(token, {
      ...this.appliedFilters(), page, pageSize: this.pageSize, timezone: this.zone,
    });
  }

  private requestPage(page: number) {
    this.loading.set(true);
    this.listError.set('');
    const history = this.activeTab() === 'history';
    const request: Observable<Page<AgendaItem>> = history
      ? this.api.history(this.token(), page, this.pageSize)
      : this.list(this.token(), page);
    return request.pipe(
      tap(result => {
        const lastPage = Math.max(1, result.total_pages);
        if (page > lastPage) {
          this.load(lastPage);
          return;
        }
        this.pagination.set(result);
        this.loading.set(false);
      }),
      catchError((error: HttpErrorResponse) => {
        this.loading.set(false);
        if (error.status === 401) this.lock('Informe um token válido para continuar.');
        else this.listError.set(history ? 'Não foi possível carregar o histórico.' : 'Não foi possível carregar a agenda.');
        return EMPTY;
      }),
    );
  }
}
