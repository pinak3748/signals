export function renderMarkdown(text: string) {
  // Split by newlines and render paragraphs
  const lines = text.split('\n');
  return (
    <div className="prose prose-sm dark:prose-invert max-w-none">
      {lines.map((line, idx) => {
        // Handle bold (**text**)
        const boldRegex = /\*\*(.+?)\*\*/g;
        const parts: React.ReactNode[] = [];
        let lastIndex = 0;
        let match;

        while ((match = boldRegex.exec(line)) !== null) {
          // Add text before match
          if (match.index > lastIndex) {
            parts.push(line.slice(lastIndex, match.index));
          }
          // Add bold text
          parts.push(
            <strong key={`bold-${idx}-${match.index}`}>{match[1]}</strong>
          );
          lastIndex = match.index + match[0].length;
        }
        // Add remaining text
        if (lastIndex < line.length) {
          parts.push(line.slice(lastIndex));
        }

        if (parts.length === 0) {
          parts.push(line);
        }

        if (line.trim() === '') {
          return <br key={idx} />;
        }

        return <p key={idx}>{parts}</p>;
      })}
    </div>
  );
}
