%% FIG_LGR  Lugar de las raíces del lazo de posición con el PI de diseño (Kp = 27.5, Ki = 1).
% G(s) = 0.636 e^{-0.0088 s} / (s (0.0085 s + 1)), retardo con Padé de primer orden.
% La ganancia del lugar es Kp: L(s) = Kp (s + Ki/Kp)/s * G(s). Salida: lgr.pdf
here = fileparts(mfilename('fullpath'));
Kp = 27.5; Ki = 1;
s = tf('s');
G = 0.636*pade(exp(-0.0088*s), 1)/(s*(0.0085*s + 1));
L1 = (s + Ki/Kp)/s*G;                        % lazo con ganancia unitaria: el lugar varía Kp
zeta = 0.59;                                 % sobreimpulso del 10 %
p = rlocus(L1, Kp);
f = figure('Units', 'centimeters', 'Position', [2 2 16 9], 'Color', 'w');
rlocus(L1); hold on
h = findobj(gca, 'Type', 'line'); set(h, 'LineWidth', 1.2);
plot(real(p), imag(p), 'ks', 'MarkerSize', 8, 'MarkerFaceColor', [0.85 0.42 0.17]);
r = 400; a = acos(zeta);
plot([0 -r*cos(a)], [0 r*sin(a)], 'k--', [0 -r*cos(a)], [0 -r*sin(a)], 'k--');
xlim([-300 20]); ylim([-160 160]); grid on
title(''); xlabel('Eje real [s^{-1}]'); ylabel('Eje imaginario [s^{-1}]');
text(-r*cos(a)*0.35, r*sin(a)*0.35 + 12, '\zeta = 0.59 (M_p = 10 %)', 'FontSize', 9);
text(real(p(1)) + 5, imag(p(1)) + 14, sprintf('K_p = %.1f', Kp), 'FontSize', 9);
fprintf('Polos en Kp = %.1f:\n', Kp); disp(p(:));
exportgraphics(f, fullfile(here, 'lgr.pdf'), 'ContentType', 'vector');
close(f);
