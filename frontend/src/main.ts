import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { Component, computed, DestroyRef, effect, ElementRef, inject, signal, viewChild } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NonNullableFormBuilder, ReactiveFormsModule } from '@angular/forms';
import { bootstrapApplication } from '@angular/platform-browser';
import { catchError, debounceTime, EMPTY, Subject, switchMap, tap } from 'rxjs';

import { AppointmentsApiService } from './appointments-api.service';
import type { Appointment, Page } from './appointments-api.service';

const emptyPage: Page<Appointment> = { items: [], page: 1, page_size: 1, total: 0, total_pages: 0 };
const emptyFilters = { q: '', date: '' };
const dayFormat = new Intl.DateTimeFormat('pt-BR', {
  weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
});
const compactDay = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short' });
const clockFormat = new Intl.DateTimeFormat('pt-BR', { hour: '2-digit', minute: '2-digit' });

@Component({
  selector: 'bookflow-root',
  imports: [ReactiveFormsModule],
  templateUrl: './agenda.html',
})
class AgendaComponent {
  private readonly api = inject(AppointmentsApiService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly token = signal('');
  private readonly schedule = viewChild<ElementRef<HTMLElement>>('schedule');
  private readonly pageRequests = new Subject<number | null>();
  private readonly appliedFilters = signal(emptyFilters);
  private readonly zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  private requestedPage = 1;
  private pageSize = 1;

  readonly unlocked = computed(() => Boolean(this.token()));
  readonly checkingAccess = signal(false);
  readonly accessError = signal('');
  readonly pagination = signal(emptyPage);
  readonly loading = signal(false);
  readonly listError = signal('');
  readonly today = dayFormat.format(new Date());
  readonly filterForm = inject(NonNullableFormBuilder).group(emptyFilters);
  readonly filtering = computed(() => Boolean(this.appliedFilters().q || this.appliedFilters().date));

  constructor() {
    this.pageRequests.pipe(
      switchMap(page => page === null ? EMPTY : this.requestPage(page)),
      takeUntilDestroyed(),
    ).subscribe();
    this.filterForm.valueChanges.pipe(debounceTime(250), takeUntilDestroyed())
      .subscribe(() => this.applyFilters());

    effect(onCleanup => {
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
    this.load(1);
  }

  private list(token: string, page: number) {
    return this.api.list(token, {
      ...this.appliedFilters(), page, pageSize: this.pageSize, timezone: this.zone,
    });
  }

  private requestPage(page: number) {
    this.loading.set(true);
    this.listError.set('');
    return this.list(this.token(), page).pipe(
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
        else this.listError.set('Não foi possível carregar a agenda.');
        return EMPTY;
      }),
    );
  }
}

bootstrapApplication(AgendaComponent, { providers: [provideHttpClient()] })
  .catch(error => console.error(error));
