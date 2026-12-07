import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';

interface Person {
  name: string;
  cpf: string;
}

export interface AppointmentInput {
  client: Person & { email: string };
  professional: Person;
  starts_at: string;
  ends_at: string;
}

export interface Appointment extends AppointmentInput {
  id: string;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
}

type AppointmentPage = Page<Appointment>;

export interface AppointmentHistoryEvent {
  id: number;
  appointment?: Appointment;
  operation: 'created' | 'updated' | 'deleted';
  occurred_at: string;
  changes: { field: string; before?: string; after?: string }[];
}

interface ListOptions {
  page: number;
  pageSize: number;
  q: string;
  date: string;
  timezone: string;
}

const appointmentsUrl = '/api/appointments';

@Injectable({ providedIn: 'root' })
export class AppointmentsApiService {
  private readonly http = inject(HttpClient);

  private headers(token: string) {
    return { Authorization: 'Bearer ' + token };
  }

  list(token: string, { page, pageSize, q, date, timezone }: ListOptions) {
    const params: Record<string, string | number> = { page, page_size: pageSize };
    if (q) params['q'] = q;
    if (date) {
      params['date'] = date;
      params['timezone'] = timezone;
    }
    return this.http.get<AppointmentPage>(appointmentsUrl, { headers: this.headers(token), params });
  }

  history(token: string, page: number, pageSize: number, appointmentId?: string) {
    const params: Record<string, string | number> = { page, page_size: pageSize };
    if (appointmentId) params['appointment_id'] = appointmentId;
    return this.http.get<Page<AppointmentHistoryEvent>>(appointmentsUrl + '/history', {
      headers: this.headers(token), params,
    });
  }

  create(token: string, payload: AppointmentInput) {
    return this.http.post<Appointment>(appointmentsUrl, payload, { headers: this.headers(token) });
  }

  update(token: string, appointment: Appointment, payload: AppointmentInput) {
    return this.http.put<Appointment>(appointmentsUrl + '/' + appointment.id, payload, {
      headers: this.headers(token), params: { expected_updated_at: appointment.updated_at },
    });
  }

  delete(token: string, id: string) {
    return this.http.delete<void>(appointmentsUrl + '/' + id, { headers: this.headers(token) });
  }
}
