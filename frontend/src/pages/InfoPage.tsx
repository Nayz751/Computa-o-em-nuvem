import { useAuth } from '../context/AuthContext';
import { PageLayout } from '../components/layout/PageLayout';
import { PageIntro } from '../components/common/PageIntro';
import { ButtonLink } from '../components/common/Button';

const CONTENT = {
  how: {
    line1: 'Do mural à sua foto.', line2: 'Em quatro passos.', eyebrow: 'COMO FUNCIONA',
    description: 'O TraceMark conecta corredores e fotógrafos esportivos.',
    steps: [
      ['Encontre', 'Pesquise por prova, cidade ou fotógrafo no mural público.'],
      ['Visualize', 'Veja a prévia com marca d’água, o fotógrafo e o valor de cada foto.'],
      ['Comente', 'Entre na sua conta e deixe um comentário na foto.'],
      ['Acompanhe', 'Fotos novas aparecem no mural na hora, sem recarregar a página.'],
    ],
  },
  photographers: {
    line1: 'Seu olhar em movimento.', line2: 'Seu trabalho em evidência.', eyebrow: 'PARA FOTÓGRAFOS',
    description: 'Publique suas fotos de prova; a plataforma protege o original com marca d’água.',
    steps: [
      ['Publique', 'Envie uma ou várias fotos de uma vez e organize por evento.'],
      ['Proteja', 'A marca d’água é aplicada automaticamente; só você vê o original.'],
      ['Seja avisado', 'Receba uma notificação assim que cada foto for publicada no mural.'],
      ['Gerencie', 'Corrija título e valor ou exclua fotos quando quiser.'],
    ],
  },
} as const;

export function InfoPage({ kind }: { kind: keyof typeof CONTENT }) {
  const { currentUser } = useAuth();
  const c = CONTENT[kind];
  let cta = <ButtonLink to="/cadastro" variant="accent">Criar cadastro</ButtonLink>;
  if (kind === 'how') cta = <ButtonLink to="/" variant="accent">Ver o mural</ButtonLink>;
  else if (currentUser?.role === 'FOTOGRAFO') cta = <ButtonLink to="/admin/enviar" variant="accent">Publicar fotos</ButtonLink>;
  else if (currentUser) cta = <ButtonLink to="/" variant="accent">Ver o mural</ButtonLink>;

  return (
    <PageLayout>
      <PageIntro line1={c.line1} line2={c.line2} eyebrow={c.eyebrow} description={c.description} />
      <ol className="steps">
        {c.steps.map(([title, text], i) => (
          <li key={title} className="steps__item"><span className="steps__n">{i + 1}</span><h2>{title}</h2><p>{text}</p></li>
        ))}
      </ol>
      <div className="cta-row">{cta}</div>
    </PageLayout>
  );
}
