import { provideHttpClient } from '@angular/common/http';
import { bootstrapApplication } from '@angular/platform-browser';

import { AgendaComponent } from './components/agenda/agenda';

bootstrapApplication(AgendaComponent, { providers: [provideHttpClient()] })
  .catch(error => console.error(error));
