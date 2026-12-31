function cleanTitle(filename) {
        return filename.replace(/\.[^/.]+$/, '').replace(/[-_]/g, ' ').trim();
    }

    function naturalCompare(a, b) {
        return a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' });
    }

    function detectEpisodeNumber(filename) {
        const ascii = String(filename || '').replace(/[٠-٩]/g, digit => String('٠١٢٣٤٥٦٧٨٩'.indexOf(digit)));
        const stem = ascii.replace(/\.[^/.]+$/, '');
        const patterns = [
            /s\s*\d{1,4}\s*[-._ ]*e\s*(\d{1,5})/i,
            /s\s*\d{1,4}[-._ ]+(\d{1,5})/i,
            /(?:\bep(?:isode)?\s*|الحلقة\s*|ح\s*)(\d{1,5})/i,
            /^\s*(\d{1,5})(?:[\s._-]+|$)/i,
            /(?:^|[\s._-])(?:e|ep)(\d{1,5})(?=$|[\s._-])/i,
        ];
        for (const pattern of patterns) {
            const match = stem.match(pattern);
            if (match) {
                const number = Number(match[1]);
                if (Number.isSafeInteger(number) && number > 0 && number <= 99999) return number;
            }
        }
        return null;
    }
export { cleanTitle, naturalCompare, detectEpisodeNumber };
