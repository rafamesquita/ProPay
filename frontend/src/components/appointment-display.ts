const cpfLength = 11;

export function cpfDigits(value: string): string {
  return value.replace(/[^0-9]/g, '').slice(0, cpfLength);
}

export function maskCpf(value: string): string {
  const digits = cpfDigits(value);
  const groups = [digits.slice(0, 3), digits.slice(3, 6), digits.slice(6, 9)];
  const suffix = digits.slice(9);
  return groups.filter(Boolean).join('.') + (suffix ? '-' + suffix : '');
}
const historyFormat = new Intl.DateTimeFormat('pt-BR', { dateStyle: 'short', timeStyle: 'medium' });

export const historyOperations = { created: 'Criado', updated: 'Editado', deleted: 'Excluído' };

export const fieldLabels: Record<string, string> = {
  'client.name': 'Nome do cliente', 'client.cpf': 'CPF do cliente', 'client.email': 'E-mail',
  'professional.name': 'Nome do profissional', 'professional.cpf': 'CPF do profissional',
  starts_at: 'Início', ends_at: 'Término',
};

export function historyDate(value: string): string {
  return historyFormat.format(new Date(value));
}
