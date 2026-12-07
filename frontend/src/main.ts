import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, DestroyRef, effect, ElementRef, inject, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { bootstrapApplication } from '@angular/platform-browser';
import { catchError, debounceTime, EMPTY, Observable, Subject, Subscription, switchMap, tap } from 'rxjs';

import { AppointmentsApiService } from './appointments-api.service';
import type { Appointment, AppointmentHistoryEvent, AppointmentInput, Page } from './appointments-api.service';

import { localInput, resolveLocalTime } from './local-time';

type AgendaTab = 'appointments' | 'history';
type AgendaItem = Appointment | AppointmentHistoryEvent;

const emptyPage: Page<AgendaItem> = { items: [], page: 1, page_size: 1, total: 0, total_pages: 0 };
const emptyFilters = { q: '', date: '' };
const cpfLength = 11;
const cpfPattern = /^[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}$/;
const namePattern = /^(?=.*\p{L})[\p{L}\p{M} ]+$/u;
const nameValidators = [Validators.required, Validators.maxLength(200), Validators.pattern(namePattern)];

function nameCharacters(value: string): string {
  return value.replace(/[^\p{L}\p{M} ]/gu, '');
}

function cpfDigits(value: string): string {
  return value.replace(/[^0-9]/g, '').slice(0, cpfLength);
}

function maskCpf(value: string): string {
  const digits = cpfDigits(value);
  const groups = [digits.slice(0, 3), digits.slice(3, 6), digits.slice(6, 9)];
  const suffix = digits.slice(9);
  return groups.filter(Boolean).join('.') + (suffix ? '-' + suffix : '');
}
const dayFormat = new Intl.DateTimeFormat('pt-BR', {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
});
const compactDay = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short' });
const clockFormat = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' });

const historyFormat = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'medium' });
const historyPageSize = 5;
const fieldLabels: Record<string, string> = {
  'client.name': 'Nome do cliente', 'client.cpf': 'CPF do cliente', 'client.email': 'E-mail',
  'professional.name': 'Nome do profissional', 'professional.cpf': 'CPF do profissional',
  starts_at: 'Início', ends_at: 'Término',
};
const timeErrors = {
  invalid: 'Informe uma data e hora válidas.',
  nonexistent: 'Esse horário não existe no fuso do navegador. Escolha outro horário.',
  ambiguous: 'Esse horário ocorre duas vezes no fuso do navegador. Escolha outro horário.',
};

@Component({
  selector: 'bookflow-root',
  imports: [NgTemplateOutlet, ReactiveFormsModule],
  templateUrl: './agenda.html',
})
class AgendaComponent {
  private readonly api = inject(AppointmentsApiService);
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly destroyRef = inject(DestroyRef);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly token = signal('');
  private readonly schedule = viewChild<ElementRef<HTMLElement>>('schedule');
  private readonly pageRequests = new Subject<number | null>();
  private writeRequest?: Subscription;
  private historyRequest?: Subscription;
  private historyAppointmentId: string | null = null;
  private historyPage = 0;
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
  readonly saving = signal(false);
  readonly toast = signal<{ message: string; kind: 'success' | 'error'; target: 'page' | 'editor' | 'delete' } | null>(null);
  private readonly currentTime = signal(Date.now());
  private toastTimer?: ReturnType<typeof setTimeout>;
  readonly editing = signal<Appointment | null>(null);
  readonly pendingDelete = signal<Appointment | null>(null);
  readonly deleting = signal(false);
  readonly history = signal<AppointmentHistoryEvent[]>([]);
  readonly historyLoading = signal(false);
  readonly historyHasMore = signal(false);
  readonly historyError = signal('');
  readonly historyClient = signal('');
  readonly historyOperations = { created: 'Criado', updated: 'Editado', deleted: 'Excluído' };
  readonly today = dayFormat.format(new Date());
  readonly filterForm = this.fb.group(emptyFilters);
  readonly filtering = computed(() => Boolean(this.appliedFilters().q || this.appliedFilters().date));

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
    const clock = setInterval(() => this.currentTime.set(Date.now()), 1000);
    this.destroyRef.onDestroy(() => {
      clearInterval(clock);
      clearTimeout(this.toastTimer);
    });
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
    this.clearHistory();
    this.activeTab.set('appointments');
    this.selectedHistoryEvent.set(null);
    this.host.nativeElement.querySelectorAll<HTMLDialogElement>('dialog[open]').forEach(dialog => dialog.close());
    this.form.reset();
    this.editing.set(null);
    this.pendingDelete.set(null);
    this.saving.set(false);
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

  canEdit(item: Appointment, now = this.currentTime()): boolean {
    return Date.parse(item.starts_at) > now;
  }

  open(dialog: HTMLDialogElement, item: Appointment | null = null): void {
    if (item && !this.canEdit(item, Date.now())) return;
    this.editing.set(item);
    this.form.reset(item ? {
      clientName: item.client.name, clientCpf: maskCpf(item.client.cpf), email: item.client.email,
      professionalName: item.professional.name, professionalCpf: maskCpf(item.professional.cpf),
      start: localInput(item.starts_at), end: localInput(item.ends_at),
    } : {});
    dialog.showModal();
  }

  close(dialog: HTMLDialogElement): void {
    if (!this.saving()) dialog.close();
  }

  openHistory(dialog: HTMLDialogElement, appointment: Appointment): void {
    this.clearHistory();
    this.historyAppointmentId = appointment.id;
    this.historyHasMore.set(true);
    this.historyClient.set(appointment.client.name);
    dialog.showModal();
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
          this.lock('O token mudou. Informe o novo valor para continuar.');
          return;
        }
        this.historyError.set('Não foi possível carregar o histórico.');
      },
    });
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

  displayCpf(value: string): string {
    return maskCpf(value);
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
  historyDate(value: string): string { return historyFormat.format(new Date(value)); }
  historyValue(field: string, value: string): string {
    return field === 'starts_at' || field === 'ends_at' ? this.historyDate(value) : value;
  }

  confirmDelete(dialog: HTMLDialogElement, item: Appointment): void {
    this.pendingDelete.set(item);
    dialog.showModal();
  }

  dismissDialogToast(target: 'editor' | 'delete'): void {
    if (this.toast()?.target === target) this.dismissToast();
  }

  dismissToast(): void {
    clearTimeout(this.toastTimer);
    this.toast.set(null);
  }

  private showToast(kind: 'success' | 'error', message: string, target: 'page' | 'editor' | 'delete' = 'page'): void {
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
          this.lock('O token mudou. Informe o novo valor para continuar.');
          this.showToast('error', 'Sessão expirada. Informe o token novamente.');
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

  restrictName(input: HTMLInputElement, field: 'clientName' | 'professionalName'): void {
    const name = nameCharacters(input.value);
    if (input.value === name) return;

    const cursor = nameCharacters(input.value.slice(0, input.selectionStart ?? input.value.length)).length;
    this.form.controls[field].setValue(name);
    input.setSelectionRange(cursor, cursor);
  }

  formatCpf(input: HTMLInputElement, field: 'clientCpf' | 'professionalCpf'): void {
    const formatted = maskCpf(input.value);
    if (input.value === formatted) return;

    const cursor = maskCpf(input.value.slice(0, input.selectionStart ?? input.value.length)).length;
    this.form.controls[field].setValue(formatted);
    input.setSelectionRange(cursor, cursor);
  }

  save(dialog: HTMLDialogElement): void {
    if (!this.unlocked() || this.saving()) return;
    this.dismissToast();
    const existing = this.editing();
    if (existing && !this.canEdit(existing, Date.now())) {
      this.showToast('error', 'Agendamentos já iniciados não podem ser editados.', 'editor');
      return;
    }
    if (this.form.invalid) {
      this.form.markAllAsTouched();
      this.showToast('error', 'Confira os campos obrigatórios. Use letras e espaços nos nomes e 11 dígitos em cada CPF.', 'editor');
      return;
    }

    const fields = this.form.getRawValue();
    const start = resolveLocalTime(fields.start, existing?.starts_at);
    const end = resolveLocalTime(fields.end, existing?.ends_at);
    if ('error' in start) {
      this.showToast('error', 'Início · ' + timeErrors[start.error], 'editor');
      return;
    }
    if ('error' in end) {
      this.showToast('error', 'Término · ' + timeErrors[end.error], 'editor');
      return;
    }
    if (Date.parse(start.iso) < Date.now()) {
      this.showToast('error', 'O início deve ser agora ou no futuro.', 'editor');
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
    this.writeRequest = request.pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.close(dialog);
        this.showToast('success', existing ? 'Agendamento atualizado.' : 'Agendamento criado.');
        this.load();
      },
      error: (error: HttpErrorResponse) => {
        this.saving.set(false);
        if (error.status === 401) {
          this.close(dialog);
          this.lock('O token mudou. Informe o novo valor para continuar.');
          this.showToast('error', 'Sessão expirada. Informe o token novamente.');
          return;
        }
        const response = error.error;
        const labels = Array.isArray(response?.fields)
          ? response.fields.map((field: string) => fieldLabels[field]).filter(Boolean)
          : [];
        const message = [404, 409, 412, 422].includes(error.status) && typeof response?.message === 'string'
          ? response.message : 'Não foi possível salvar. Tente novamente.';
        this.showToast('error', labels.length ? message + ' Campos: ' + labels.join(', ') + '.' : message, 'editor');
        if (error.status === 412) this.load();
      },
    });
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

bootstrapApplication(AgendaComponent, { providers: [provideHttpClient()] })
  .catch(error => console.error(error));
